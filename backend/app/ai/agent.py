"""Ask agent.

Code drives the flow (required info, max 3 questions, read-back, tool calls, safety checks).
Gemma does the language work: understanding (interpreter), choosing tools on general questions
(Ollama function calling), and writing the final reply from tool results.

Yields (event, data) tuples which the router turns into Server-Sent Events:
  step {key} · token {text} · audio {url, n} · question {text, options, photo, slot} · readback {summary, message_id}
  dose {cards} · photo_request {reason} · sources [..] · done {message_id} · error {message}
"""
import json, logging, queue, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from sqlmodel import Session
from .. import refdata
from ..db import engine
from ..models.tables import Chat, Message
from . import interpreter, tools, llm, guards, tts, textnorm, answer as rag_answer
from .. import clock
from ..texts import T, TP

log = logging.getLogger("agent")
_tts_pool = ThreadPoolExecutor(max_workers=3)  # clips are still played in order (futures are read in order)
_work = ThreadPoolExecutor(max_workers=4)  # slow steps (Gemma, photo check) run here so voice clips can be sent meanwhile
MAX_QUESTIONS = 1  # Round 3: at most one question back; other gaps get defaults that the read-back shows
NOT_SURE_SCORE = 2.0

REQUIRED = {
    "dose": ["pest", "crop", "tank_l", "acres"],
    "fertiliser": ["crop", "acres", "crop_age_days"],
    "disease": ["crop", "symptoms", "crop_age_days"],
    "when_to_spray": ["place"],   # spraying depends on the weather, not on the crop
}
READBACK_TYPES = {"dose", "fertiliser"}

# Every fixed sentence lives in frontend/src/i18n/ta.json / en.json under "bot" (never written by the LLM).
Q = {k: TP(f"bot.ask.q.{k}") for k in ("crop", "pest", "acres", "tank_l", "crop_age_days", "place", "symptoms")}
NOT_SURE = TP("bot.ask.notSure")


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
        return [{"label": f"{n} {T('bot.unit.acre', lang)}", "value": f"{n} {T('bot.unit.acres', lang)}"} for n in (0.5, 1, 2, 3, 5)]
    if slot == "tank_l":
        return [{"label": f"{n} {T('bot.unit.L', lang)}", "value": f"{n} {T('bot.unit.litre', lang)}"} for n in (10, 15, 16, 20)]
    if slot == "crop_age_days":
        return [{"label": f"{n} {T('bot.unit.days', lang)}", "value": f"{n} {T('bot.unit.days', lang)}"} for n in (15, 30, 45, 60, 90)]
    if slot == "place":
        return [{"label": (r.get("village_ta") if ta else r["village"]) or r["village"], "value": r["village"]} for r in refdata.rows("soil_village")][:8]
    return []


def fill_awaited(slot, text, st):
    """Try to read the answer to the question we just asked without the LLM."""
    t = interpreter.words_to_digits(text)
    if slot == "fix":  # after "No, change it" on a read-back: take whatever the farmer corrected
        cs = interpreter.code_slots(interpreter.glossary.correct(text)[0])
        if not cs:
            return None
        st["slots"].update(cs)
        return "fixed"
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
    if not s.get("pest") and s.get("chemical"):
        uses = {(r["crop_id"], r["pest_id"]) for r in refdata.rows("pesticide_use") if r["chemical"].lower() == str(s["chemical"]).lower()}
        if len(uses) == 1:
            s["crop"], s["pest"] = s.get("crop") or next(iter(uses))[0], next(iter(uses))[1]
    if not s.get("crop") and s.get("pest"):
        p = refdata.one("pests", pest_id=s["pest"])
        if p:
            s["crop"] = p["crop_id"]


def missing(st):
    s = st["slots"]
    if st.get("type") == "disease" and st.get("photo_v2"):
        return []  # Round 4 photo diagnosis: the photo itself says the crop; the answer asks for a new photo if unsure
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
        parts.append(f"{fmt(s['acres'])} {T('bot.unit.acres', lang)}")
    if s.get("tank_l"):
        parts.append(T("bot.ask.rbTank", lang, n=fmt(s["tank_l"])))
    if s.get("crop_age_days") is not None and st["type"] == "fertiliser":
        parts.append(T("bot.ask.rbAge", lang, n=fmt(s["crop_age_days"])))
    what = T("bot.ask.readbackDose" if st["type"] == "dose" else "bot.ask.readbackFert", lang)
    return T("bot.ask.readback", lang, what=what, details=", ".join(parts))


def sent(x):
    """Data text used inside a sentence: end it with a full stop so sentences don't run together."""
    x = (x or "").strip()
    return x if not x or x[-1] in ".?!" else x + "."


def fmt(n):
    return str(int(n)) if float(n) == int(float(n)) else str(n)


# ---------------------------------------------------------------- streaming helpers
class EmptyAnswer(ValueError):
    pass


class Speaker:
    """Speaks sentences in order in a background thread; yields audio events as they finish."""

    def __init__(self, lang, msg_key):
        self.lang, self.futs, self.sent, self.files = lang, [], 0, []

    def add(self, sentence):
        # neural voice: whole sentences (natural rhythm); offline voices: short pieces so the first clip is ready quickly
        for chunk in voice_chunks(sentence, 240 if tts.neural() else 70):
            self.futs.append(_tts_pool.submit(tts.synth, chunk, self.lang))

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


def voice_chunks(sentence, limit=70):
    """Cut a long sentence at ; : , so each voice clip is short (the text on screen is unchanged)."""
    sentence = sentence.strip().lstrip("-*• ").strip()
    if not sentence:
        return []
    if len(sentence) <= limit:
        return [sentence]
    parts = re.split(r"(?<=[;:,])\s+", sentence)
    out, cur = [], ""
    for part in parts:
        if cur and len(cur) + 1 + len(part) > limit:
            out.append(cur); cur = part
        else:
            cur = f"{cur} {part}".strip()
    if cur:
        out.append(cur)
    if len(out) > 1 and len(out[0]) < 12:  # never a tiny first clip like "First:"
        out[:2] = [out[0] + " " + out[1]]
    return out


def waiting(fut, speaker):
    """Wait for a background step while still sending finished voice clips. Use: result = yield from waiting(...)."""
    while not fut.done():
        if speaker:
            yield from speaker.ready()
        time.sleep(0.05)
    if speaker:
        yield from speaker.ready()
    return fut.result()


def pumped(make_gen):
    """Run a blocking generator (the LLM stream) in a thread. Yields its items, and None every 50 ms while waiting."""
    q, stop = queue.Queue(), threading.Event()

    def run():
        try:
            for x in make_gen():
                if stop.is_set():
                    break
                q.put(("v", x))
        except Exception as e:
            q.put(("e", e))
        q.put(("d", None))
    threading.Thread(target=run, daemon=True).start()
    try:
        while True:
            try:
                kind, x = q.get(timeout=0.05)
            except queue.Empty:
                yield None
                continue
            if kind == "v":
                yield x
            elif kind == "e":
                raise x
            else:
                return
    finally:
        stop.set()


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


FOREIGN = re.compile(r"[^\u0000-\u024F\u0B80-\u0BFF\u2000-\u206F\u20B9\u00A0-\u00FF\s]")  # keep Latin, Tamil, punctuation, ₹


def clean_script(sentence: str) -> str:
    return re.sub(r"\s{2,}", " ", FOREIGN.sub("", sentence))


def end_stop(sentence: str) -> str:
    """A sentence or list line without end punctuation gets a full stop (shown on screen, and the voice pauses there)."""
    s = sentence.rstrip()
    return s if not s or s[-1] in ".?!।:;," else s + "."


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
        for piece in pumped(lambda: llm.stream(messages)):
            if speaker:  # send each voice clip the moment it is ready (voice starts after the first sentence)
                yield from speaker.ready()
            if piece is None:
                continue
            buf += piece
            while True:
                m = SENT_END.search(buf)
                if not m:
                    break
                sent, buf = clean_script(buf[:m.end()]).strip(), buf[m.end():]
                if not sent:
                    if m.group() == "\n" and shown:  # a line break right after a full stop: keep list lines on their own line
                        yield ("token", {"text": "\n"})
                    continue
                if m.group() == "\n":  # a list line ended by a line break, often without a full stop
                    sent = end_stop(sent)
                if not check(sent):
                    raise ValueError(f"blocked: {guards.bad_numbers(sent, allowed)}")
                shown.append(sent)
                yield from emit_text(sent, speaker)
                if m.group() == "\n":  # keep list lines on their own line
                    yield ("token", {"text": "\n"})
        buf = end_stop(clean_script(buf))
        if buf.strip():
            if not check(buf):
                raise ValueError("blocked tail")
            shown.append(buf.strip())
            yield from emit_text(buf.strip(), speaker)
        if not shown:
            raise EmptyAnswer("empty answer from the model")
    except ValueError as e:
        log.warning("answer %s — regenerating", e)
        yield ("step", {"key": "guard"})
        try:
            again = messages if not shown else messages + [{"role": "assistant", "content": " ".join(shown)},
                                         {"role": "user", "content": "Continue the answer. Use ONLY numbers that appear in FACTS. Do not repeat what you already said."}]
            retry = (yield from waiting(_work.submit(llm.chat, again, temperature=0.0), speaker))["content"] or ""
            sents = textnorm.split_sentences(retry)
            if sents and all(check(x) for x in sents):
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
        + ("Tell them to use a measuring cup (Tamil: அளவுக் கோப்பை); never suggest measuring with a bottle cap. Always mention the waiting days before harvest when you mention a pesticide. "  # not shown to farmers: LLM instruction
           "Mention non-chemical options before chemicals. Do not mix pesticides unless FACTS say mixing is allowed. " if pesticide else "") +
        "Answer only what was asked; no extra advice. No markdown, no bullet symbols, no headings. Maximum 7 sentences.\n" + kind_rules
    )


# ---------------------------------------------------------------- answers per type
def answer_dose(st, lang):
    """Every line here is a dose or safety line, so code writes it from ta.json / en.json (instant, no LLM)."""
    s = st["slots"]
    res = tools.calc_dose(s["crop"], s["pest"], s.get("chemical"), float(s["acres"]), float(s["tank_l"]))
    pest = res.get("pest") or {}
    ta = lang == "ta"
    cards = res["doses"]
    out = []
    if not res["approved"]:
        out.append(T("bot.ask.notApproved", lang, chemical=res["asked_chemical"]))
    ipm = (pest.get("ipm_ta") if ta else None) or pest.get("ipm_en")
    if ipm:
        out.append(sent(T("bot.ask.ipmFirst", lang, text=ipm)))
    thr = (pest.get("threshold_ta") if ta else None) or pest.get("threshold_en")
    if pest.get("threshold_not_stated") or not thr:
        out.append(T("bot.ask.thresholdNotStated", lang))
    else:
        out.append(sent(T("bot.ask.sprayOnlyIf", lang, text=thr)))
    for d in [c for c in cards if c.get("instruction_only") and c.get("total_product")][:1]:
        out.append(T("bot.ask.releaseLine", lang, chemical=d["chemical_ta"] if ta else d["chemical"], total=fmt(d["total_product"]),
                     unit=T(f"bot.unit.{d['unit']}", lang), acres=fmt(d["acres"])))
    for d in [c for c in cards if not c.get("instruction_only")][:1]:
        out.append(T("bot.ask.doseLine", lang, chemical=d["chemical_ta"] if ta else d["chemical"], formulation=d["formulation"],
                     per_tank=fmt(d["per_tank"]), unit=T(f"bot.unit.{d['unit']}", lang), tank_l=fmt(d["tank_l"]), tanks=d["tanks"]))
        out.append(T("bot.ask.waitLine", lang, n=d["waiting_days"]) if d.get("waiting_days") else T("bot.ask.waitUnknown", lang))
    out.append(T("bot.ask.measuringCup", lang))
    if len(cards) > 1:
        out.append(T("bot.ask.anotherOption", lang))
    return {}, "", " ".join(out), {"dose_cards": cards, "template_only": True}, res["sources"]


def answer_fertiliser(st, lang):
    """Amounts + the soil-test limit: written by code from ta.json / en.json."""
    s = st["slots"]
    res = tools.calc_fertiliser(s["crop"], float(s["acres"]), s.get("crop_age_days"))
    if res.get("error"):
        return None
    ta = lang == "ta"
    nxt = res.get("next_step")
    out = []
    if nxt:
        prods = ", ".join(T("bot.ask.fertProduct", lang, name=p["name_ta"] if ta else p["product"], kg=p["kg"], bags=p["bags"]) for p in nxt["products"])
        out.append(T("bot.ask.fertNext", lang, task=nxt["task_ta"] if ta else nxt["task_en"], **{"from": nxt["day_from"]}, until=nxt["day_until"], products=prods))
    out.append(T("bot.ask.soilTestNote", lang))
    return {}, "", " ".join(out), {"template_only": True}, res["sources"]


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
    if diagnosis and final == "healthy":   # matched healthy reference photos AND the photo check agreed
        return {}, "", T("bot.ask.photoHealthy", lang), {"template_only": True, "tail": T("bot.ask.healthyTail", lang)}, sources
    infos = [tools.pest_info(c) for c in cands if tools.pest_info(c)]
    facts["candidates"] = infos
    facts["likely"] = final
    facts["approved_treatments"] = [{"chemical": r["chemical"], "type": r["type"]} for r in refdata.rows("pesticide_use") if final and r["pest_id"] == final]
    sources += [i["source"] for i in infos if i["source"].get("url")]
    if not infos:
        return None
    p = infos[0]
    nm = lambda i: i["name_ta"] if ta else i["name_en"]
    via = "photo" if diagnosis else "words"
    # head (code, shown at once): what it looks like — names only from the data
    if final:
        head = T(f"bot.ask.{via}LooksLike", lang, name=nm(p))
    else:
        head = T(f"bot.ask.{via}MayBe", lang, names=T("bot.ask.or", lang).join(nm(i) for i in infos))
    # body (LLM, streamed): explanation only. fallback if the LLM fails or says a number that is not in the data
    tx = lambda k: (p.get(k + "_ta") if ta else None) or p.get(k + "_en")
    fb = [sent(T("bot.ask.symptomsAre", lang, text=tx("symptoms"))) if p.get("symptoms_en") else "",
          sent(T("bot.ask.ipmFirst", lang, text=tx("ipm"))) if (final and p.get("ipm_en")) else ""]
    # tail (code): the safety lines
    tail = []
    if final and p.get("threshold_en") and not p.get("threshold_not_stated"):
        tail.append(sent(T("bot.ask.chemOnlyIf", lang, text=tx("threshold"))))
    elif final:
        tail.append(T("bot.ask.thresholdNotStated", lang))
    if not final:
        tail.append(T("bot.ask.notSure", lang))
    tail.append(T("bot.ask.newPhoto", lang))
    rules = ("The app has ALREADY told the farmer what the problem looks like, and will add the safety lines itself. "
             "Write at most 3 short sentences: why the signs fit (from candidates' symptoms), and what to do today with the organic/bio option first, then prevention. "
             "If 'likely' is null, only say how to tell the candidates apart. "
             "Do NOT repeat the problem name at the start. Do NOT mention the photo, the agriculture officer, 1551, sending a new photo, chemicals or doses.")
    extra = {"head": head, "tail": " ".join(tail),
             "dose_offer": {"pest": final, "text": T("bot.ask.doseOffer", lang, name=nm(p))} if final and facts["approved_treatments"] else None}
    return facts, rules, " ".join(x for x in fb if x), extra, sources


def label_question(lab, text):
    """A read pesticide label → the official-table question {chemical, crop, pest, label}, or None (then the old rice flow)."""
    from . import pesticide
    from ..engines import cib
    if not cib.loaded() or not (lab or {}).get("readable"):
        return None
    raw = " ".join(x for x in (lab.get("chemical_raw"), lab.get("product_name")) if x)
    chem = cib.match_chemical(lab.get("chemical") or "") or cib.match_chemical(raw)
    return {"chemical": chem or lab.get("chemical_raw") or lab.get("chemical"), "crop": cib.crop_from_text(text), "pest": pesticide.pest_words(text),
            "label": {"strength_pct": pesticide.label_strength(lab), "formulation": (lab.get("formulation") or "").strip().upper() or None,
                      "chemical_raw": lab.get("chemical_raw")}}


def answer_pesticide(st, lang, text):
    from . import pesticide
    q = st.get("pest_q") or {}
    cs = interpreter.code_slots(interpreter.words_to_digits(text or ""))
    body, sources = pesticide.answer(lang, q.get("chemical"), q.get("crop"), q.get("pest"), label=q.get("label"),
                                     acres=cs.get("acres") or st["slots"].get("acres"), tank_l=cs.get("tank_l") or st["slots"].get("tank_l"))
    return {}, "", body, {"template_only": True, "blocks": True}, sources


def photo_start(st):
    """Start the photo check in the background (Round 4 pipeline if installed, else the rice-only one)."""
    from . import vision, disease
    image_id, crop = st["pending_photo"]
    return disease.start(image_id, crop) if st.get("photo_v2") else vision.start_diagnosis(image_id, crop)


def photo_result(st):
    from . import vision, disease
    image_id, crop = st["pending_photo"]
    return disease.result(image_id, crop) if st.get("photo_v2") else vision.diagnosis_result(image_id, crop)


SECTION_SCHEMA = {"type": "object", "properties": {k: {"type": "array", "items": {"type": "string"}} for k in ("signs", "why", "now", "prevent", "apart", "check")}}


def sections(facts, lang, keys, guide, fallback):
    """One Gemma call that fills named sections (each a list of short lines) from FACTS. Every line passes the number guard and the
    unsafe-phrase check; a section left empty is filled from the data (fallback). Returns {key: [lines]}."""
    allowed = guards.allowed_numbers(facts, [])
    lang_rule = "simple spoken Tamil (Tamil script); technical names may stay in English" if lang == "ta" else "simple plain English"
    prompt = (f"You are a Tamil Nadu agricultural extension officer answering a farmer. Write in {lang_rule}.\n"
              f"Fill these sections as JSON lists of 1 to 3 short sentences each (max 18 words per sentence): {', '.join(keys)}.\n" + guide +
              "\nUse ONLY FACTS. Every number must be copied from FACTS. Never give a pesticide dose or amount. No headings or bullet symbols inside the sentences."
              f"\nFACTS (JSON):\n{json.dumps(facts, ensure_ascii=False, default=str)[:6000]}")
    try:
        out = llm.chat_json([{"role": "user", "content": prompt}], temperature=0.2, schema={**SECTION_SCHEMA, "required": list(keys)})
    except Exception as e:
        log.warning("sections: %s", e); out = {}
    res = {}
    for k in keys:
        lines = []
        for x in (out.get(k) or [])[:3]:
            x = clean_script(str(x)).strip().lstrip("-•* ").strip()
            if x and not guards.bad_numbers(x, allowed) and not guards.unsafe_phrases(x):
                lines.append(end_stop(x))
        res[k] = lines or [end_stop(x) for x in fallback.get(k, []) if x]
    return res


def layout(blocks, lang):
    """[(section key, [lines])] → text with a heading line ('What it is:') and '- ' bullet lines; empty sections are skipped."""
    out = []
    for key, lines in blocks:
        lines = [l for l in lines if l]
        if lines:
            out.append(T(f"bot.sec.{key}", lang))
            out += [f"- {l}" for l in lines]
    return "\n".join(out)


def answer_photo(st, lang, d, text=""):
    """Round 4 photo diagnosis answer, in sections (What it is / Signs / Why it happens / What to do now / Prevention /
    Safety and help). Code writes everything decided (crop, name or "not sure", how sure, safety, reference); one Gemma call
    fills the explanation sections from the knowledge facts only (number-guarded, never a dose)."""
    from . import disease
    ta = lang == "ta"
    nm = lambda k: f"{k['name_ta']} ({k['name_en']})" if ta else k["name_en"]
    crop_key = d.get("crop")
    crop_name = T(f"bot.dx.cropName.{crop_key}", lang) if crop_key in disease.CROPS else None
    crop_line = [T("bot.dx.crop", lang, crop=crop_name)] if crop_name and d.get("crop_certain", True) else []
    status = d.get("status")
    done = lambda body, src=(), **kw: ({}, "", body, {"template_only": True, "blocks": True, **kw}, list(src))
    help_lines = lambda src_title: [T("bot.dx.expert", lang), T("bot.dx.limit", lang)] + ([T("bot.dx.reference", lang, title=src_title)] if src_title else [])
    if status == "not_plant":
        return done(T("bot.dx.notPlant", lang), photo_request=True)
    if status == "unsupported":
        return done(layout([("what", [T("bot.dx.unsupported", lang)]), ("next", [T("bot.dx.notAlwaysDisease", lang)]),
                            ("help", [T("bot.dx.expert", lang)])], lang), photo_request=True)
    if status == "condition":
        c = disease.condition(d.get("condition") or "")
        if c:
            alt = disease.knowledge(d["candidates"][0]["pest_id"]) if d.get("candidates") else None
            facts = {"problem": {k: c.get(k) for k in ("name_en", "signs", "check", "care")}, "not_an_infection": True,
                     "visible_in_photo": d.get("seen") or None, "other_possibility": {k: alt.get(k) for k in ("name_en", "symptoms")} if alt else None}
            sec = sections(facts, lang, ("signs", "check", "now", "prevent"),
                           "signs = what is visible in the photo and the signs of this problem; check = how to confirm it in the field (from 'check'); "
                           "now = what to do today (from 'care'); prevent = how to avoid it next time. No pesticide names.",
                           {"signs": [c["signs"]], "check": [c["check"]], "now": [c["care"]], "prevent": []})
            src = [{"title": c["source"].get("title"), "url": c["source"].get("url"), "verified": False}] if c.get("source", {}).get("url") else []
            body = layout([("what", crop_line + [T("bot.dx.condition", lang, name=c["name_ta"] if ta else c["name_en"]), T("bot.dx.sure.condition", lang)]),
                           ("signs", sec["signs"]), ("check", sec["check"]), ("now", sec["now"]), ("prevent", sec["prevent"]),
                           ("help", ([T("bot.dx.conditionAlt", lang, name=nm(alt))] if alt else []) + help_lines(c["source"].get("title")))], lang)
            return done(body, src)
    final = d.get("final")
    cands = [c["pest_id"] for c in d.get("candidates", [])]
    infos = [disease.knowledge(c) for c in ([final] if final else []) + [c for c in cands if c != final]]
    infos = [i for i in infos if i]
    if not infos:
        return done(T("bot.ask.notSure", lang), photo_request=True)
    main = infos[0]
    sources = [{"title": i["source"].get("title"), "url": i["source"].get("url"), "verified": False} for i in infos if i.get("source", {}).get("url")]
    ref_title = (main.get("source") or {}).get("title")
    if final and main.get("healthy"):
        return done(layout([("what", crop_line + [T("bot.dx.healthy", lang)]), ("next", [T("bot.ask.healthyTail", lang)]),
                            ("help", [T("bot.dx.limit", lang)])], lang), sources)
    keep = ("name_en", "pathogen", "kind", "symptoms", "conditions", "similar", "cultural", "chemicals", "note", "threshold")
    facts = {"crop": main["crop"], "confident": bool(final), "candidates": [{k: i.get(k) for k in keep} for i in infos[:2]],
             "visible_in_photo": d.get("seen") if d.get("gemma_agrees") else None}
    if final:
        viral = main.get("kind") == "viral"
        sec = sections(facts, lang, ("signs", "why", "now", "prevent"),
                       "signs = what is visible in the photo (from 'visible_in_photo' if given) and the documented signs, and how it differs from the "
                       "similar problem in 'similar'; why = the cause and the weather or field conditions that help it spread; now = what to do today: "
                       "non-chemical / cultural steps first, then " +
                       ("say clearly that no chemical can cure a virus and do NOT name any product; " if viral else
                        "you may name a chemical ONLY exactly as written in 'chemicals', with no dose, and say to confirm with the agriculture officer first; ") +
                       "prevent = how to prevent it next time. If 'note' exists, include it in 'why'.",
                       {"signs": [main.get("symptoms")], "why": [main.get("conditions")], "now": [main.get("cultural")], "prevent": []})
        bad = main["name_en"].lower()   # a line that tells the farmer to "use" the disease itself is a model mix-up: drop it
        sec["now"] = [l for l in sec["now"] if bad not in l.lower()] or [end_stop(main.get("cultural") or "")]
        safety = ([T("bot.dx.chemNote", lang)] if main.get("chemicals") else []) + \
                 ([sent(T("bot.ask.chemOnlyIf", lang, text=main["threshold"]))] if main.get("threshold") else [])
        what = crop_line + [T("bot.dx.looksLike", lang, name=nm(main), pathogen=main.get("pathogen") or "-"),
                            T(f"bot.dx.sure.{d.get('confidence_level') or 'likely'}", lang)]
        body = layout([("what", what), ("signs", sec["signs"]), ("why", sec["why"]), ("now", sec["now"]), ("prevent", sec["prevent"]),
                       ("help", safety + help_lines(ref_title))], lang)
    else:
        sec = sections(facts, lang, ("apart", "now"),
                       "apart = how the farmer can tell the candidates apart in the field (compare their 'symptoms' and 'similar'); "
                       "now = safe non-chemical steps that help in either case (from 'cultural'). Do NOT name any chemical.",
                       {"apart": [i.get("symptoms") for i in infos[:2]], "now": [main.get("cultural")]})
        oc = disease.condition(d.get("condition") or "") if d.get("condition") else None
        nxt = [T("bot.dx.unsureNext", lang)] + ([T("bot.dx.conditionOr", lang, name=oc["name_ta"] if ta else oc["name_en"])] if oc
                                                 else [T("bot.dx.notAlwaysDisease", lang)])
        body = layout([("maybe", crop_line + [T("bot.dx.mayBe", lang, names=T("bot.ask.or", lang).join(nm(i) for i in infos[:2]))]),
                       ("apart", sec["apart"]), ("now", sec["now"]), ("next", nxt), ("help", help_lines(ref_title))], lang)
    extra = {"photo_request": not final}
    pest = main.get("pest_id")
    if final and pest and any(r["pest_id"] == pest for r in refdata.rows("pesticide_use")):   # rice: the existing dose engine
        p = refdata.one("pests", pest_id=pest)
        if p:
            extra["dose_offer"] = {"pest": pest, "text": T("bot.ask.doseOffer", lang, name=p["name_ta"] if ta else p["name_en"])}
    return done(body, sources, **extra)


def day_words(iso, lang):
    from datetime import date
    d = date.fromisoformat(iso); diff = (d - clock.today()).days
    if diff == 0:
        return T("bot.ask.today", lang)
    if diff == 1:
        return T("bot.ask.tomorrow", lang)
    ta_m = ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"]
    return f"{d.day} {ta_m[d.month-1]}" if lang == "ta" else d.strftime("%-d %B")


def answer_spray_time(st, lang):
    """Pure data answer: code writes it from the weather rule (no LLM, so dates and numbers cannot be wrong)."""
    from . import weather_answer
    s = st["slots"]
    loc, _ = weather_answer.place_from_text(st.get("standard_text") or "")
    res = tools.get_weather_at(loc) if loc else tools.get_weather(s["place"])
    if res.get("error"):
        return None
    ta = lang == "ta"
    place = (res.get("place_ta") or res["place"]) if ta else res["place"]
    nc = res.get("now_check") or {}
    rule = res.get("spray_rule") or {}
    w = res["good_spray_windows"]
    now_lines = []
    if nc.get("ok_to_spray_now"):
        now_lines.append(T("bot.ask.sprayOk", lang, place=place, hours=nc["next_hours_checked"], rain=fmt(nc["max_rain_chance_pct"])))
    else:
        why, tails = [], []   # only the reasons that really stop spraying (rule limits in data/weather_rules.csv)
        if nc.get("max_rain_chance_pct") is not None and nc["max_rain_chance_pct"] > rule.get("rain_prob_gt", 60):
            why.append(T("bot.ask.whyRain", lang, n=fmt(nc["max_rain_chance_pct"]))); tails.append(T("bot.wx.washRain", lang))
        if nc.get("max_wind_kmh") is not None and nc["max_wind_kmh"] > rule.get("wind_kmh_gt", 15):
            why.append(T("bot.ask.whyWind", lang, n=fmt(round(nc["max_wind_kmh"])))); tails.append(T("bot.wx.driftWind", lang))
        tail_ = " ".join(tails)
        now_lines.append(f"{place}: " + T("bot.wx.sprayNo", lang, hours=nc.get("next_hours_checked", 12), why=", ".join(why) or T("bot.wx.badWeather", lang))
                         + (" " + tail_ if tail_ else ""))
        if w:
            now_lines.append(T("bot.ask.goodTime", lang, day=day_words(w[0]["date"], lang), time=weather_answer.clock_words(w[0]["time"], lang)))
        else:
            now_lines.append(T("bot.ask.noGoodTime", lang))
    when_lines = []
    stage = crop_stage_pests(s.get("crop"), lang)
    if stage:
        when_lines.append(stage)
    when_lines += [T("bot.wx.sprayEtl", lang), T("bot.wx.sprayHow", lang), T("bot.wx.sprayOffer", lang)]
    text_ = "\n".join([T("bot.sec.spraynow", lang), *["- " + x for x in now_lines], T("bot.sec.spraywhen", lang), *["- " + x for x in when_lines]])
    return {}, "", text_, {"template_only": True, "blocks": True}, res["sources"]


def crop_stage_pests(crop, lang):
    """'Your paddy is on day 37 (tillering): watch for stem borer, leaf folder.' from My Farm + pests.csv day windows."""
    try:
        from ..services import farm as farm_svc
        from ..models.tables import FarmCrop
        from sqlmodel import select
        with Session(engine) as ses:
            crops = ses.exec(select(FarmCrop).where(FarmCrop.status == "active")).all()
        fc = next((c for c in crops if crop and farm_svc.pest_crop(c.crop_id) == farm_svc.pest_crop(crop)), None) or (crops[0] if len(crops) == 1 else None)
        if not fc:
            return None
        day = (clock.today() - fc.sowing_date).days
        if day < 0:
            return None
        pc = farm_svc.pest_crop(fc.crop_id)
        names = []
        for p in refdata.rows("pests"):
            if p.get("crop_id") == pc and p["type"] != "healthy":
                lo, hi = farm_svc.pest_days(p, fc.crop_id)
                if lo <= day <= hi:
                    names.append(p["name_ta"] if lang == "ta" else p["name_en"])
        c = refdata.one("crops", crop_id=fc.crop_id) or {}
        stg = refdata.stage_at(fc.crop_id, day) or {}
        if not names:
            return None
        return T("bot.wx.stagePests", lang, crop=c.get("name_ta" if lang == "ta" else "name_en", fc.crop_id), day=day,
                 stage=stg.get("stage_ta" if lang == "ta" else "stage_en", ""), pests=", ".join(names[:3]))
    except Exception as e:
        log.warning("stage pests: %s", e)
        return None


def answer_price(st, lang):
    """Pure data answer from the (sample) mandi table, written by code."""
    crop = st["slots"].get("crop") or "paddy"
    res = tools.get_mandi(crop)
    if res.get("error") or not res.get("markets"):
        return None
    ta = lang == "ta"
    ms = sorted(res["markets"], key=lambda m: -m["modal"])[:3]
    out = [T("bot.ask.priceSample", lang)]
    for m in ms:
        tr = m.get("trend") or "steady"
        out.append(T("bot.ask.priceLine", lang, market=(m.get("market_ta") or m["market"]) if ta else m["market"], modal=fmt(m["modal"]),
                     per_kg=m["modal_per_kg"], trend=T(f"bot.ask.trend.{tr}", lang) if tr in ("rising", "falling", "steady", "up", "down") else tr))
    return {}, "", " ".join(out), {"template_only": True}, res["sources"]


def answer_rag(st, lang, text):
    """Round 3: search the data → one Gemma call with facts + last 8 turns → streamed answer (see answer.py)."""
    standard = st.get("standard_text") or text
    problem = bool(st.get("problem"))
    hits, crop, pest, msgs, sources, facts = rag_answer.prepare(st, lang, text, standard, history(st["chat_id"], 17), problem)
    extra = {"messages": msgs}
    if problem:
        extra["photo_request"] = True
    pest = pest or st["slots"].get("pest")
    if pest and any(r["pest_id"] == pest for r in refdata.rows("pesticide_use")) and not interpreter.NO_CHEM_RX.search(standard):
        p = refdata.one("pests", pest_id=pest)
        if p:
            extra["dose_offer"] = {"pest": pest, "text": T("bot.ask.doseOffer", lang, name=p["name_ta"] if lang == "ta" else p["name_en"])}
    if crop:
        st["slots"]["crop"] = st["slots"].get("crop") or crop
    return facts, "", rag_answer.fallback_from_facts(hits, lang), extra, sources


# ---------------------------------------------------------------- main entry
def handle(chat_id: int, text: str, image_id: int | None = None, spoke: bool = False, confirm: bool = False, unclear: bool = False,
           ui_lang: str | None = None):
    """Safety net: whatever fails inside, the farmer gets a real reply (officer / 1551), never a half or empty one."""
    got_done = False
    try:
        for ev in _handle(chat_id, text, image_id, spoke, confirm, unclear, ui_lang):
            got_done = got_done or ev[0] == "done"
            yield ev
    except Exception as e:
        log.exception("ask failed: %s", e)
        if got_done:
            return
        try:
            lang = load(chat_id).get("lang", "ta")
        except Exception:
            lang = "ta"
        msg = L(NOT_SURE, lang)
        yield ("token", {"text": " " + msg})
        yield ("done", {"message_id": save_msg(chat_id, "assistant", msg, lang, extra={"not_sure": True})})


YES_RX = re.compile(r"^\s*(ஆம்|ஆமா|ஆமாம்|சரி|சரிதான்|yes|yeah|yep|correct|right|ok)\b", re.I)


def _handle(chat_id: int, text: str, image_id: int | None = None, spoke: bool = False, confirm: bool = False, unclear: bool = False,
            ui_lang: str | None = None):
    st = load(chat_id)
    st["chat_id"] = chat_id
    st.setdefault("slots", {})
    st.setdefault("questions", 0)
    lang = st.get("lang", "ta")
    if not confirm:
        lang = interpreter.detect_lang(text) if text else lang
        if ui_lang in ("ta", "en") and (image_id or st.get("photo_chat")):
            lang = ui_lang  # Round 4: photo diagnosis (and that chat's follow-ups) answer in the app's language setting
        st["lang"] = lang
        img_url = None
        if image_id:
            from ..models.tables import Photo
            with Session(engine) as ses:
                ph = ses.get(Photo, image_id)
                img_url = f"/api/uploads/{ph.path}" if ph else None
        save_msg(chat_id, "user", text or "", lang, extra={"image_id": image_id, "image_url": img_url, "spoke": spoke})
    st["spoke"] = spoke if not confirm else st.get("spoke", False)
    # unclear speech: confirm once ("You said: …, correct?") before answering
    if not confirm and st.get("confirm_text"):
        pending = st.pop("confirm_text")
        if YES_RX.match(text or ""):
            text, st["spoke"] = pending, True
        elif text.strip() == T("bot.ask.no", lang):
            msg = T("bot.ask.sayAgain", lang)
            yield from emit_text(msg, None)
            save_state(chat_id, st)
            yield ("done", {"message_id": save_msg(chat_id, "assistant", msg, lang)}); return
    elif unclear and spoke and text and not image_id and not st.get("awaiting"):
        msg = T("bot.ask.youSaid", lang, text=text)
        opts = [{"label": T("bot.ask.yes", lang), "value": T("bot.ask.yes", lang)}, {"label": T("bot.ask.no", lang), "value": T("bot.ask.no", lang)}]
        st["confirm_text"] = text
        save_state(chat_id, st)
        yield ("question", {"text": msg, "options": opts, "photo": False, "slot": "confirm_speech"})
        yield from emit_text(msg, None)
        yield ("done", {"message_id": save_msg(chat_id, "assistant", msg, lang, extra={"question": {"slot": "confirm_speech", "options": opts, "photo": False}})})
        return
    speaker = Speaker(lang, chat_id)
    english_query = text
    steps_done = []
    said = []  # fixed sentences already shown in this reply (e.g. "OK, let me check."), saved with the message

    def say(key):
        msg = T(key, lang)
        said.append(msg)
        return emit_text(msg, speaker)

    def asave(text_, **kw):
        return save_msg(chat_id, "assistant", " ".join(said + [text_]).strip(), lang, **kw)

    if not confirm:
        filled = False
        aw = st.get("awaiting")
        if aw and text:
            v = fill_awaited(aw, text, st)
            if v is not None:
                if aw != "fix":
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
            if label_photo:  # "I bought this, how much?" + bottle photo: the photo says what it is
                it = {**interpreter.code_slots(text), "type": "dose", "lang": "ta" if interpreter.TA_RE.search(text) else interpreter.detect_lang(text)}
            else:
                it = interpreter.route(text) if text else {}
                # Round 4: pesticide questions answered from the official CIB&RC table — unless it is the rice dose flow the app
                # already handles with a read-back (a rice pest from pests.csv, and the product is in the hand-checked rice file)
                from . import pesticide as _pz
                from ..engines import cib
                in_rice_file = bool(it.get("chemical")) and any(
                    r["chemical"].lower() == str(it["chemical"]).lower() for r in refdata.rows("pesticide_use"))
                rice_flow = it.get("type") == "dose" and it.get("crop") in (None, "paddy", "paddy_samba") and (
                    (it.get("pest") and (not it.get("chemical") or in_rice_file))
                    or (not it.get("pest") and in_rice_file and cib.crop_from_text(text) in (None, "rice")))  # no other crop named: the old flow infers the rice pest
                pq = None if rice_flow or image_id else _pz.wants_pesticide(text, "rice" if it.get("crop") in ("paddy", "paddy_samba") else None)
                if pq:
                    it = {**it, "type": "pesticide"}
                    st["pest_q"] = pq
            st["standard_text"] = it.get("standard_text") or text
            english_query = it.get("english_query", text)
            new_type = it.get("type")
            keep = aw and st.get("type") and len(text.split()) <= 4  # a short reply to our question is not a new question
            if keep:
                pass
            elif new_type == "pesticide":
                st["type"] = "pesticide"; st["questions"] = 0; st.pop("readback", None)
            elif new_type in REQUIRED or new_type in ("price", "weather"):
                if st.get("type") and new_type != st.get("type") and not aw:
                    st["slots"] = {"crop": st["slots"].get("crop")}
                    st["questions"] = 0
                    st.pop("readback", None)
                st["type"] = new_type
            elif (not st.get("type") and st.get("last_type") in ("price", "when_to_spray", "weather") and len(text.split()) <= 3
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
                lab = yield from waiting(_work.submit(vision.read_label_for_chat, image_id), speaker)
                st["label"] = lab
                pq = label_question(lab, text)
                if pq:   # Round 4: the product's official approved uses (CIB&RC), any crop
                    st["type"], st["pest_q"], st["photo_chat"] = "pesticide", pq, True
                elif lab.get("chemical"):
                    st["slots"]["chemical"] = lab["chemical"]
                    st["type"] = "dose"
                else:
                    msg = T("bot.ask.labelUnreadable", lang)
                    yield from emit_text(msg, speaker)
                    mid = asave(msg, extra={"photo_request": True})
                    save_state(chat_id, st); yield ("photo_request", {"reason": "label"})
                    yield ("done", {"message_id": mid}); return
            else:
                st["type"] = "disease"
                q = vision.photo_quality(image_id)  # fast check by code
                pq = None
                if q["problems"] == ["no_leaf"]:   # no leaf colours: maybe a pesticide bottle or packet sent without words
                    lab = yield from waiting(_work.submit(vision.read_label_for_chat, image_id), speaker)
                    pq = label_question(lab, text) if (lab or {}).get("chemical") or (lab or {}).get("chemical_raw") else None
                    if pq:
                        st["label"] = lab
                        st["type"], st["pest_q"], st["photo_chat"] = "pesticide", pq, True
                if not pq and not q["ok"]:
                    msg = vision.retake_text(q["problems"])[lang]
                    yield from emit_text(msg, speaker)
                    mid = asave(msg, extra={"photo_request": True, "quality": q})
                    save_state(chat_id, st); yield ("photo_request", {"reason": "retake"})
                    yield ("done", {"message_id": mid}); return
                if not pq:
                    # the slow part (photo matching + Gemma vision) runs in the background while we ask what is missing
                    from . import disease as _dz
                    if _dz.available():  # Round 4: any supported crop; crop only from the farmer's own words, never a default
                        st["pending_photo"] = [image_id, _dz.crop_from_text(text)]
                        st["photo_v2"] = st["photo_chat"] = True
                    else:
                        st["pending_photo"] = [image_id, st["slots"].get("crop") or "paddy"]
                        st.pop("photo_v2", None)
                    st.pop("diagnosis", None)
                    st["slots"]["symptoms"] = st["slots"].get("symptoms") or "photo"
        except Exception as e:
            log.warning("photo failed: %s", e)
    elif st.get("diagnosis") and st.get("type") == "disease":
        diagnosis = st["diagnosis"]

    infer(st)
    if st.get("pending_photo"):
        photo_start(st)

    # ---- ask what is missing (one question at a time, max 3)
    miss = missing(st) if st.get("type") in REQUIRED else []
    if miss and st["questions"] < MAX_QUESTIONS:
        slot = miss[0]
        q = L(Q[slot], lang)
        lab = st.get("label") or {}
        if lab.get("chemical") and not st.get("label_said"):  # say what we read on the label (use the photo in the answer)
            what = " ".join(x for x in (lab.get("chemical_raw") or lab["chemical"], lab.get("strength"), lab.get("formulation")) if x)
            q = T("bot.ask.labelRead", lang, what=what) + " " + q
            st["label_said"] = True
        st["awaiting"] = slot
        st["questions"] += 1
        opts = options_for(slot, st, lang)
        photo = slot in ("symptoms", "pest")
        yield ("question", {"text": q, "options": opts, "photo": photo, "slot": slot})
        yield from emit_text(q, speaker)
        yield from speaker.ready(wait=True)
        mid = asave(q, audio=speaker.files, extra={"question": {"slot": slot, "options": opts, "photo": photo}})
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
            mid = asave(msg)
            st["type"] = None; st["questions"] = 0; save_state(chat_id, st)
            yield ("done", {"message_id": mid}); return

    # ---- read-back before any dose / money answer
    if st.get("type") in READBACK_TYPES and not confirm:
        summary = readback_text(st, lang)
        yield from emit_text(summary, speaker)
        yield from speaker.ready(wait=True)
        mid = asave(summary, audio=speaker.files, extra={"readback": {"summary": summary}})
        st["readback_msg"] = mid
        save_state(chat_id, st)
        yield ("readback", {"summary": summary, "message_id": mid})
        yield ("done", {"message_id": mid})
        return

    # ---- photo check result (usually finished while the farmer answered our question)
    if st.get("pending_photo") and st.get("type") == "disease":
        fut = photo_start(st)
        yield ("step", {"key": "photo"})
        try:
            yield from waiting(fut, speaker)
            diagnosis = photo_result(st)
            if diagnosis.get("final"):
                if diagnosis.get("engine") == "disease":   # Round 4 labels: only rice ones are pests.csv ids (dose engine)
                    from . import disease as _dz
                    k = _dz.knowledge(diagnosis["final"]) or {}
                    if k.get("pest_id"):
                        st["slots"]["pest"] = k["pest_id"]
                    if k.get("crop") == "rice":
                        st["slots"]["crop"] = "paddy"
                    else:
                        st["slots"].pop("crop", None)  # tomato, banana …: not a My Farm crop id; never keep the profile's paddy
                else:
                    st["slots"]["pest"] = diagnosis["final"]
            st["diagnosis"] = diagnosis
        except Exception as e:
            log.warning("photo failed: %s", e)
        st.pop("pending_photo", None)

    # ---- tools + answer
    typ = st.get("type") or "general"
    result, extra_steps = None, []
    try:
        if typ == "dose":
            yield ("step", {"key": "dose"}); result = answer_dose(st, lang)
        elif typ == "fertiliser":
            yield ("step", {"key": "dose"}); result = answer_fertiliser(st, lang)
        elif typ == "pesticide":
            yield ("step", {"key": "dose"}); result = answer_pesticide(st, lang, text)
        elif typ == "disease" and diagnosis and diagnosis.get("status") == "not_plant" and st.get("photo_ids"):
            # not a plant: maybe a pesticide bottle or packet sent without words → read the label
            from . import vision
            lab = yield from waiting(_work.submit(vision.read_label_for_chat, st["photo_ids"][-1]), speaker)
            pq = label_question(lab, text)
            if pq:
                st["pest_q"], typ = pq, "pesticide"
                result = answer_pesticide(st, lang, text)
            else:
                result = answer_photo(st, lang, diagnosis, text)
        elif typ == "disease" and diagnosis and diagnosis.get("engine") == "disease":
            yield ("step", {"key": "search"}); result = answer_photo(st, lang, diagnosis, text)
        elif typ == "disease":
            yield ("step", {"key": "search"}); result = yield from waiting(_work.submit(answer_disease, st, lang, diagnosis), speaker)
        elif typ == "when_to_spray":
            yield ("step", {"key": "weather"}); result = answer_spray_time(st, lang)
        elif typ == "price":
            yield ("step", {"key": "search"}); result = answer_price(st, lang)
        elif typ == "weather":
            from . import weather_answer
            yield ("step", {"key": "weather"}); result = weather_answer.answer(st, lang, st.get("standard_text") or text)
    except Exception as e:
        log.exception("tool error: %s", e)
        result = None
    if not result:  # general question, or a tool that failed: search the data and let Gemma answer from it
        typ = typ if typ in ("general",) else "general"
        yield ("step", {"key": "search"})
        try:
            result = answer_rag(st, lang, text)
        except Exception as e:
            log.exception("search failed: %s", e)
            result = None

    if not result:
        msg = L(NOT_SURE, lang)
        yield from emit_text(msg, speaker)
        yield from speaker.ready(wait=True)
        mid = asave(msg, audio=speaker.files, extra={"not_sure": True})
        st["type"] = None; st["questions"] = 0; st["slots"] = {}
        save_state(chat_id, st)
        yield ("done", {"message_id": mid})
        return

    facts, rules, fallback, extra, sources = result
    if extra.get("dose_cards"):
        yield ("dose", {"cards": extra["dose_cards"]})
    if diagnosis and diagnosis.get("matches"):
        if diagnosis.get("engine") == "disease":  # show the disease name under each matched reference photo, not the internal id
            from . import disease as _dz
            for m_ in diagnosis["matches"]:
                lab_ = _dz.labels().get(m_["label"])
                if lab_:
                    m_["label"] = lab_["name_ta"] if lang == "ta" else lab_["name_en"]
        yield ("matches", {"photos": diagnosis["matches"], "final": diagnosis.get("final"), "seen": diagnosis.get("seen")})
    tail = extra.pop("tail", "") if isinstance(extra, dict) else ""
    head = extra.pop("head", "") if isinstance(extra, dict) else ""
    blocks = bool(extra.pop("blocks", False)) if isinstance(extra, dict) else False  # photo answers: head / body / tail on their own lines
    gap = "\n" if blocks else " "
    if head:  # code-written first sentence, shown before the LLM starts
        yield from emit_text(head, speaker)
        if blocks:
            yield ("token", {"text": "\n"})
    if extra.get("template_only"):
        if blocks:   # sectioned answer: keep each heading / bullet on its own line
            for line_ in [x for x in fallback.split("\n") if x.strip()]:
                yield from emit_text(line_, speaker)
                yield ("token", {"text": "\n"})
        else:
            yield from emit_text(fallback, speaker)
        final_text = fallback
        extra = {k: v for k, v in extra.items() if k != "template_only"}
    else:
        final_text = None
    user_texts = [m["content"] for m in history(chat_id, 16)]  # the farmer's words and our earlier (checked) answers
    allowed = guards.allowed_numbers(facts, user_texts)
    msgs = extra.pop("messages", None) or [
        {"role": "system", "content": system_prompt(lang, rules, typ in ("dose", "disease", "general"))},
        {"role": "user", "content": f"FACTS (JSON):\n{json.dumps(facts, ensure_ascii=False, default=str)[:6000]}\n\nFarmer's question: {text or '(see earlier)'}"}]
    if final_text is None:
        gen = guarded_stream(msgs, allowed, speaker, fallback)
        try:
            while True:
                ev = next(gen)
                yield ev
        except StopIteration as stop:
            final_text = stop.value or ""
    if head:
        final_text = (head + gap + final_text).strip()
    if tail:
        if blocks:
            yield ("token", {"text": "\n"})
        yield from emit_text(tail, speaker)
        final_text = (final_text + gap + tail).strip()
    yield from speaker.ready(wait=True)
    dedup = []
    for s_ in sources:
        if s_ and s_.get("url") and s_["url"] not in [d["url"] for d in dedup]:
            dedup.append(s_)
    if not (final_text or "").strip():  # never an empty reply
        final_text = L(NOT_SURE, lang)
        yield from emit_text(final_text, speaker)
    if extra.get("dose_offer"):
        yield ("dose_offer", extra["dose_offer"])
    if extra.get("photo_request"):
        if not re.search(r"photo|புகைப்பட|போட்டோ|படம்", final_text or "", re.I):  # the photo request is never left to chance
            ask = T("bot.ask.photoAsk", lang)
            yield from emit_text(ask, speaker)
            yield from speaker.ready(wait=True)
            final_text = (final_text + " " + ask).strip()
        yield ("photo_request", {"reason": "problem"})
    yield ("sources", {"sources": dedup})
    final_text = re.sub(r"\s+-\s(?=\S)", "\n- ", final_text or "").strip()  # keep list lines on their own lines when saved
    extra_save = {k: v for k, v in extra.items() if v}
    if diagnosis:
        extra_save["diagnosis"] = {k: diagnosis.get(k) for k in ("final", "matches", "seen", "candidates")}
    mid = asave(final_text, audio=speaker.files, sources=dedup, extra=extra_save)
    # crop health follow-up (R2-5): background check, never slows the answer; uses only this chat's words
    try:
        from ..services import followups
        asked = [m["content"] for m in history(chat_id, 8) if m["role"] == "user" and m["content"] and m["content"] != "📷"]
        q_words = " / ".join(asked[-3:]) or (st["slots"].get("symptoms") or "")
        if st["slots"].get("pest"):
            q_words += f" (problem found: {st['slots']['pest']})"
        # Gemma only checks messages that code already sees as a crop problem (keeps Gemma free for the next question)
        if st.get("problem") or st["slots"].get("pest") or typ in ("disease", "dose"):
            followups.after_answer_async(chat_id, q_words, typ, st["slots"].get("crop"))
    except Exception as e:
        log.warning("follow-up check skipped: %s", e)
    # finished one question: keep crop (and place) for the next one
    st = {**st, "last_type": typ, "type": None, "questions": 0, "awaiting": None, "slots": {k: st["slots"].get(k) for k in ("crop", "place", "acres", "tank_l") if st["slots"].get(k)}}
    st.pop("diagnosis", None)
    save_state(chat_id, st)
    yield ("done", {"message_id": mid, "audio": [f"/api/audio/{f}" for f in speaker.files]})
