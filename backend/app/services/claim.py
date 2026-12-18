"""Disaster Claim (section 4.5). Plain code decides the questions, the to-do path and every task.
The AI only (1) pulls facts out of what the farmer said and (2) names which situation a 'Need help' message is.
All task texts come from claim_rules.json (SAMPLE until checked)."""
import json, logging, re
from datetime import datetime, timedelta
from sqlmodel import Session, select
from .. import refdata, clock
from ..db import engine
from ..models.tables import Claim, ClaimMessage, ClaimTask, Photo, Alert
from ..ai import llm, interpreter, tools

log = logging.getLogger("claim")

CAUSES = {  # id: (ta, en)
    "heavy_rain": ("கனமழை / வெள்ளம்", "Heavy rain / flood"),
    "cyclone": ("புயல் / பலத்த காற்று", "Cyclone / strong wind"),
    "drought": ("வறட்சி", "Drought"),
    "pest": ("பூச்சி / நோய்", "Pest / disease"),
    "fire": ("தீ", "Fire"),
    "other": ("மற்றவை", "Other"),
}
CAUSE_WORDS = {
    "heavy_rain": r"மழை|வெள்ள|தண்ணீர் தேங்|rain|flood|water",
    "cyclone": r"புயல்|காற்று|cyclone|wind|storm",
    "drought": r"வறட்சி|காய்ந்து|தண்ணி இல்ல|drought|dry",
    "pest": r"பூச்சி|நோய்|புழு|pest|insect|disease",
    "fire": r"தீ|fire|burn",
}
END = r"(?=[\s,.!?]|$)"   # \b does not work after Tamil vowel signs
YES = r"^(ஆம்|ஆமா|ஆமாம்|ஆமாங்க|ஓம்|பண்ணிருக்கேன்|செய்திருக்கேன்|yes|yeah|ya|haan|aama|aamaa)" + END
NO = r"^(இல்லை|இல்ல|இல்லீங்க|வேண்டாம்|பண்ணல|no|nope|illa|illai)" + END
DK = r"தெரியாது|தெரியல|தெரியலை|don.?t know|not sure|theriyathu|theriyala"

# Question order. Never asked twice: each slot is asked at most once ("asked" list in claim state).
SLOTS = ["farmer_name", "village", "survey_no", "event_at", "crop", "acres", "cause", "insured", "loanee"]
Q = {
    "farmer_name": ("உங்கள் பெயர் என்ன?", "What is your name?"),
    "village": ("உங்கள் வயல் எந்த ஊரில் உள்ளது?", "Which village is your field in?"),
    "survey_no": ("வயலின் சர்வே எண் என்ன? (சிட்டா/அடங்கலில் இருக்கும்)", "What is the survey number of the field? (It is on your chitta/adangal)"),
    "event_at": ("இது எப்போது நடந்தது?", "When did this happen?"),
    "crop": ("எந்த பயிர் சேதமானது?", "Which crop was damaged?"),
    "acres": ("எத்தனை ஏக்கர் சேதம்?", "How many acres are damaged?"),
    "cause": ("சேதத்துக்கு காரணம் என்ன?", "What caused the damage?"),
    "insured": ("இந்த பயிருக்கு PMFBY பயிர் காப்பீடு செய்தீர்களா?", "Is this crop insured under PMFBY?"),
    "loanee": ("இந்த பயிருக்கு வங்கியில் பயிர்க் கடன் வாங்கினீர்களா?", "Did you take a crop loan from a bank for this crop?"),
}
FIRST_Q = ("உங்கள் பயிருக்கு என்ன ஆனது? பேசுங்கள் அல்லது எழுதுங்கள்.", "What happened to your crop? Speak or type.")
PHOTOS_MSG = ("நன்றி. இப்போது 4 புகைப்படங்கள் எடுங்கள்.", "Thank you. Now take 4 photos.")
PHOTO_SLOTS = ["field", "closeup", "corner", "other"]


def L(pair, lang):
    return pair[0] if lang == "ta" else pair[1]


def rules():
    return refdata.claim_rules() or {}


# ---------------------------------------------------------------- state helpers
def add_msg(s: Session, cid, role, text, extra=None, audio=None):
    m = ClaimMessage(claim_id=cid, role=role, text=text, extra_json=json.dumps(extra or {}, ensure_ascii=False, default=str),
                     audio_paths_json=json.dumps(audio or []))
    s.add(m); s.commit(); s.refresh(m)
    return m


def asked(s: Session, cid) -> set:
    out = set()
    for m in s.exec(select(ClaimMessage).where(ClaimMessage.claim_id == cid, ClaimMessage.role == "assistant")):
        q = json.loads(m.extra_json).get("slot")
        if q:
            out.add(q)
    return out


def value(c: Claim, slot):
    return c.event_at if slot == "event_at" else getattr(c, slot)


# ---------------------------------------------------------------- reading answers (code first, AI only for the first story)
def parse_date(text: str):
    t = text.lower().strip()
    today = clock.today()
    if re.search(r"இன்று|இன்னைக்கு|இன்னிக்கு|today|innaiku", t):
        return datetime.combine(today, datetime.min.time()).replace(hour=clock.now().hour)
    if re.search(r"நேற்று முன்|நேத்து முன்|day before yesterday", t):
        return datetime.combine(today - timedelta(days=2), datetime.min.time()).replace(hour=12)
    if re.search(r"நேற்று|நேத்து|நேத்திக்கு|yesterday|nethu", t):
        return datetime.combine(today - timedelta(days=1), datetime.min.time()).replace(hour=12)
    m = re.search(r"(\d+)\s*(நாள்|நாளைக்கு|days?)\s*(முன்|ago|munnadi|முன்னாடி)?", interpreter.words_to_digits(t))
    if m and int(m.group(1)) < 60:
        return datetime.combine(today - timedelta(days=int(m.group(1))), datetime.min.time()).replace(hour=12)
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?", t)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else today.year
        y = y + 2000 if y < 100 else y
        try:
            dt = datetime(y, mo, d, 12)
            return dt if dt.date() <= today else None
        except ValueError:
            return None
    return None


def parse_yes_no(text: str):
    t = text.strip().lower()
    if re.search(DK, t):
        return "dont_know"
    if re.search(YES, t):
        return "yes"
    if re.search(NO, t):
        return "no"
    return None


def parse_cause(text: str):
    for k, (ta, en) in CAUSES.items():
        if text.strip() in (ta, en):
            return k
    for k, rx in CAUSE_WORDS.items():
        if re.search(rx, text, re.I):
            return k
    return None


def read_slot(slot, text):
    """Answer to the question we asked. Returns the value or None (then we accept it as 'not known' — never ask twice)."""
    t = text.strip()
    if not t:
        return None
    if slot == "farmer_name":
        return t[:60]
    if slot == "village":
        p = tools.find_place(t)
        return {"village": p["name"], "village_ta": p.get("name_ta"), "district": p["district"]} if p else {"village": t[:60], "district": None}
    if slot == "survey_no":
        m = re.search(r"\d+[\d/A-Za-z-]*", interpreter.words_to_digits(t))
        return m.group(0) if m else (None if re.search(DK, t, re.I) else t[:30])
    if slot == "event_at":
        return parse_date(t)
    if slot == "crop":
        return interpreter.match_crop(t) or (None if re.search(DK, t, re.I) else t[:30])
    if slot == "acres":
        return interpreter.parse_number_for("acres", interpreter.words_to_digits(t)) or _plain_number(t)
    if slot == "cause":
        return parse_cause(t) or "other"
    if slot in ("insured", "loanee"):
        return parse_yes_no(t)
    return None


def _plain_number(t):
    m = re.search(r"\d+(?:\.\d+)?", interpreter.words_to_digits(t))
    return float(m.group(0)) if m else None


STORY_SCHEMA = {"type": "object", "properties": {
    "crop": {"type": "string"}, "acres": {"type": "number"}, "cause": {"type": "string", "enum": list(CAUSES)},
    "when": {"type": "string"}, "village": {"type": "string"}, "farmer_name": {"type": "string"}, "survey_no": {"type": "string"},
    "summary_en": {"type": "string"}}, "required": ["cause"]}


def read_story(text: str) -> dict:
    """First answer ('what happened?'): AI pulls out facts; code checks each one against the words actually said."""
    out = {}
    try:
        j = llm.chat_json([{"role": "system", "content":
                            "Extract facts from a farmer's description of crop damage. Use ONLY what is said; empty string / 0 if not said. "
                            "when: the words the farmer used for the date (e.g. 'yesterday', '2 days ago', '12/12'). cause: one of the enum values. "
                            "summary_en: one short English sentence of what happened."},
                           {"role": "user", "content": text}], schema=STORY_SCHEMA)
    except Exception as e:
        log.warning("story extract failed: %s", e)
        j = {}
    digits = interpreter.words_to_digits(text)
    crop = interpreter.match_crop(text) or (interpreter.match_crop(j.get("crop", "")) if j.get("crop") else None)
    if crop:
        out["crop"] = crop
    acres = interpreter.parse_number_for("acres", digits)
    if acres:
        out["acres"] = acres
    elif j.get("acres") and re.search(rf"\b{re.escape(str(j['acres']).rstrip('0').rstrip('.'))}\b", digits):
        out["acres"] = float(j["acres"])
    cause = parse_cause(text) or (j.get("cause") if j.get("cause") in CAUSES else None)
    if cause:
        out["cause"] = cause
    when = parse_date(text) or (parse_date(j["when"]) if j.get("when") else None)
    if when:
        out["event_at"] = when
    p = tools.find_place(text) or (tools.find_place(j["village"]) if j.get("village") and j["village"] in text else None)
    if p:
        out["village"] = {"village": p["name"], "village_ta": p.get("name_ta"), "district": p["district"]}
    if j.get("farmer_name") and j["farmer_name"] in text:
        out["farmer_name"] = j["farmer_name"]
    if j.get("survey_no") and re.sub(r"\s", "", j["survey_no"]) in re.sub(r"\s", "", digits):
        out["survey_no"] = j["survey_no"]
    out["summary_en"] = (j.get("summary_en") or "")[:200]
    return out


def apply(c: Claim, slot, v):
    if v is None:
        return
    if slot == "village":
        c.village, c.district = v["village"], v.get("district") or c.district
    elif slot == "event_at":
        c.event_at = v
    else:
        setattr(c, slot, v)


# ---------------------------------------------------------------- conversation
def options_for(slot, lang):
    ta = lang == "ta"
    yn = [("ஆம்", "Yes"), ("இல்லை", "No"), ("தெரியாது", "Don't know")]
    if slot in ("insured", "loanee"):
        return [{"label": a if ta else b, "value": a if ta else b} for a, b in (yn if slot == "insured" else yn[:2])]
    if slot == "event_at":
        return [{"label": x, "value": x} for x in (["இன்று", "நேற்று", "2 நாள் முன்", "3 நாள் முன்"] if ta else ["Today", "Yesterday", "2 days ago", "3 days ago"])]
    if slot == "cause":
        return [{"label": L(v, lang), "value": L(v, lang)} for v in CAUSES.values()]
    if slot == "crop":
        seen, out = set(), []
        for r in refdata.rows("crops"):
            if r["crop_id"] not in seen:
                seen.add(r["crop_id"]); out.append({"label": r["name_ta"] if ta else r["name_en"], "value": r["name_ta"] if ta else r["name_en"]})
        return out[:6]
    if slot == "acres":
        return [{"label": f"{x} {'ஏக்கர்' if ta else 'acres'}", "value": f"{x} {'ஏக்கர்' if ta else 'acres'}"} for x in ("0.5", "1", "2", "3", "5")]
    if slot == "village":
        return [{"label": (r.get("village_ta") if ta else None) or r["village"], "value": (r.get("village_ta") if ta else None) or r["village"]}
                for r in refdata.rows("soil_village")][:8]
    if slot == "survey_no":
        return [{"label": "தெரியாது" if ta else "Don't know", "value": "தெரியாது" if ta else "Don't know"}]
    return []


def next_question(s: Session, c: Claim):
    done = asked(s, c.id)
    for slot in SLOTS:
        if value(c, slot) in (None, "") and slot not in done:
            return slot
    return None


def ask(s: Session, c: Claim, slot, prefix=""):
    q = (prefix + " " if prefix else "") + L(Q[slot], c.lang)
    m = add_msg(s, c.id, "assistant", q, {"slot": slot, "options": options_for(slot, c.lang)})
    return m


def to_photos(s: Session, c: Claim, prefix=""):
    c.status = "photos"; s.add(c); s.commit()
    return add_msg(s, c.id, "assistant", (prefix + " " if prefix else "") + L(PHOTOS_MSG, c.lang), {"stage": "photos"})


def heard_text(c: Claim, got: dict):
    """Repeat back what we understood from the story (read-back, never new facts)."""
    ta = c.lang == "ta"
    parts = []
    if got.get("crop"):
        r = refdata.one("crops", crop_id=got["crop"])
        parts.append((r["name_ta"] if ta else r["name_en"]) if r else got["crop"])
    if got.get("acres"):
        parts.append(f"{fmt(got['acres'])} {'ஏக்கர்' if ta else 'acres'}")
    if got.get("cause"):
        parts.append(L(CAUSES[got["cause"]], c.lang))
    if got.get("event_at"):
        parts.append(got["event_at"].strftime("%d-%m-%Y"))
    if got.get("village"):
        parts.append((got["village"].get("village_ta") if ta else None) or got["village"]["village"])
    if not parts:
        return ""
    return ("புரிந்தது: " if ta else "Understood: ") + ", ".join(parts) + "."


def fmt(n):
    return str(int(n)) if float(n) == int(float(n)) else str(n)


def answer(cid: int, text: str, spoke: bool):
    """One step of the claim conversation. Returns the new assistant message(s)."""
    with Session(engine) as s:
        c = s.get(Claim, cid)
        if not c:
            raise KeyError("claim not found")
        c.spoke = c.spoke or spoke
        if interpreter.TA_RE.search(text or ""):
            c.lang = "ta"
        add_msg(s, cid, "user", text, {"spoke": spoke})
        last = s.exec(select(ClaimMessage).where(ClaimMessage.claim_id == cid, ClaimMessage.role == "assistant")
                      .order_by(ClaimMessage.id.desc())).first()
        slot = json.loads(last.extra_json).get("slot") if last else None
        prefix = ""
        if slot == "story":
            got = read_story(text)
            for k, v in got.items():
                if k != "summary_en":
                    apply(c, k, v)
            c.cause = c.cause or got.get("cause")
            st = {"story": text[:1000], "summary_en": got.get("summary_en", "")}
            c.state_json = json.dumps(st, ensure_ascii=False)
            prefix = heard_text(c, got)
        elif slot:
            apply(c, slot, read_slot(slot, text))
        s.add(c); s.commit(); s.refresh(c)
        nxt = next_question(s, c)
        msg = ask(s, c, nxt, prefix) if nxt else to_photos(s, c, prefix)
        return msg.id


def start(lang="ta"):
    with Session(engine) as s:
        c = Claim(lang=lang, status="collecting", event_at=None)
        s.add(c); s.commit(); s.refresh(c)
        add_msg(s, c.id, "assistant", L(FIRST_Q, lang), {"slot": "story"})
        return c.id


# ---------------------------------------------------------------- photos
DAMAGE_SCHEMA = {"type": "object", "properties": {"damage_visible": {"type": "boolean"}, "seen": {"type": "string"}}, "required": ["damage_visible"]}


def check_damage(path) -> dict:
    """Vision double-check: is crop damage visible? (advice only — a photo is never rejected for this)."""
    from ..ai import vision
    try:
        m = llm.chat([{"role": "user", "content": "Is crop damage (flattened, flooded, dried, burnt, eaten or diseased plants) visible in this field photo? "
                                                   "Reply JSON: damage_visible, seen = one short sentence.",
                       "images": [vision.b64_jpeg(vision.open_image(path), 768)]}], fmt=DAMAGE_SCHEMA, temperature=0)
        return json.loads(m.get("content") or "{}")
    except Exception as e:
        log.warning("damage check failed: %s", e)
        return {}


def photos_of(s: Session, cid):
    out = {}
    for p in s.exec(select(Photo).where(Photo.purpose.startswith(f"claim{cid}_")).order_by(Photo.id)):
        out[p.purpose.split("_", 1)[1]] = p   # last one per slot wins
    return out


# ---------------------------------------------------------------- report + to-do
def deadline(c: Claim):
    h = rules().get("deadlines_hours")
    return (c.event_at + timedelta(hours=h)) if (c.event_at and h) else None


def choose_path(c: Claim) -> str:
    """insured (or not sure) & within 72 h → on time; insured & later → late; not insured → not_insured."""
    if c.insured == "no":
        return "not_insured"
    dl = deadline(c)
    return "insured_late" if dl and clock.now() > dl else "insured_on_time"


def make_tasks(s: Session, c: Claim):
    r = rules()
    path = choose_path(c)
    c.path = path
    have = {t.task_key for t in s.exec(select(ClaimTask).where(ClaimTask.claim_id == c.id))}
    for i, key in enumerate(r.get("paths", {}).get(path, [])):
        if key in have:
            continue
        t = r["tasks"].get(key)
        if not t:
            continue
        s.add(ClaimTask(claim_id=c.id, task_key=key, text=t["text_en"], text_ta=t["text_ta"], help_en=t.get("help_tips_en", ""),
                        help_ta=t.get("help_tips_ta", ""), kind=t.get("kind", "action"), sort=i * 10,
                        reminder_at=deadline(c) - timedelta(hours=12) if (t.get("deadline_hours") and deadline(c)) else None))
    c.status = "todo"
    s.add(c); s.commit()


def report(cid) -> dict:
    with Session(engine) as s:
        c = s.get(Claim, cid)
        if not c:
            raise KeyError("claim not found")
        if not s.exec(select(ClaimTask).where(ClaimTask.claim_id == cid)).first():
            make_tasks(s, c)
            s.refresh(c)
        crop = refdata.one("crops", crop_id=c.crop) if c.crop else None
        ph = photos_of(s, cid)
        st = json.loads(c.state_json or "{}")
        return {
            "id": c.id, "farmer_name": c.farmer_name,
            "village": " / ".join(x for x in dict.fromkeys([((refdata.one("soil_village", village=c.village) or {}).get("village_ta")), c.village]) if x) or None, "district": c.district, "survey_no": c.survey_no,
            "crop": c.crop, "crop_ta": crop["name_ta"] if crop else c.crop, "crop_en": crop["name_en"] if crop else c.crop,
            "acres": c.acres, "cause": c.cause, "cause_ta": L(CAUSES.get(c.cause, CAUSES["other"]), "ta") if c.cause else None,
            "cause_en": L(CAUSES.get(c.cause, CAUSES["other"]), "en") if c.cause else None,
            "event_at": c.event_at, "insured": c.insured, "loanee": c.loanee, "docket_no": c.docket_no,
            "story": st.get("story"), "summary_en": st.get("summary_en"), "created_at": c.created_at, "made_at": clock.now(),
            "photos": [{"slot": k, "url": f"/api/uploads/{p.path}", "lat": p.lat, "lon": p.lon, "taken_at": p.taken_at,
                        "quality_ok": p.quality_ok} for k, p in sorted(ph.items(), key=lambda kv: PHOTO_SLOTS.index(kv[0]) if kv[0] in PHOTO_SLOTS else 9)],
            "sample_rules": not rules().get("verified"),
        }


def tasks_view(cid) -> dict:
    r = rules()
    with Session(engine) as s:
        c = s.get(Claim, cid)
        if not c:
            raise KeyError("claim not found")
        ts = s.exec(select(ClaimTask).where(ClaimTask.claim_id == cid)).all()
        ts = sorted(ts, key=lambda t: (t.status == "done", t.sort if t.status != "done" else 0, t.completed_at or datetime.min))
        crop = refdata.one("crops", crop_id=c.crop) if c.crop else None
        dl = deadline(c)
        return {
            "claim": {"id": c.id, "path": c.path, "docket_no": c.docket_no, "event_at": c.event_at, "village": c.village,
                      "village_ta": (refdata.one("soil_village", village=c.village) or {}).get("village_ta") if c.village else None,
                      "survey_no": c.survey_no, "crop_ta": crop["name_ta"] if crop else c.crop, "crop_en": crop["name_en"] if crop else c.crop,
                      "acres": c.acres, "insured": c.insured, "farmer_name": c.farmer_name},
            "deadline": dl, "now": clock.now(), "helplines": r.get("helplines", {}),
            "relief_note_en": r.get("latest_relief_note_en"), "relief_note_ta": r.get("latest_relief_note_ta"),
            "relief_threshold_pct": r.get("relief_threshold_pct"), "relief_go_url": r.get("relief_go_url"),
            "sources": r.get("sources", []), "verified": bool(r.get("verified")),
            "tasks": [{"id": t.id, "key": t.task_key, "text_en": t.text, "text_ta": t.text_ta, "help_en": t.help_en, "help_ta": t.help_ta,
                       "kind": t.kind, "status": t.status, "completed_at": t.completed_at, "reminder_at": t.reminder_at} for t in ts],
        }


def set_task(cid, tid, done: bool):
    with Session(engine) as s:
        t = s.get(ClaimTask, tid)
        if not t or t.claim_id != cid:
            raise KeyError("task not found")
        t.status = "done" if done else "pending"
        t.completed_at = clock.now() if done else None
        s.add(t); s.commit()


# ---------------------------------------------------------------- "Need help?" — what did the office say?
SITUATIONS = ["not_insured", "bring_documents", "surveyor_coming", "below_33", "no_answer", "docket_given", "unknown"]
SIT_WORDS = {
    "not_insured": r"காப்பீடு (இல்ல|இல்லை|செய்யல)|insur\w* (not|illa)|not insured|காப்பீடு பண்ணல",
    "bring_documents": r"அடங்கல்|சிட்டா|ஆவணம்|document|adangal|chitta|பட்டா",
    "surveyor_coming": r"ஆய்வாளர்|சர்வேயர்|surveyor|வருவாங்க|வருவார்|will come|visit",
    "below_33": r"33|முப்பத்து மூன்று|குறைவா|below|less than",
    "no_answer": r"எடுக்கல|எடுக்கவில்லை|பதில் இல்ல|no answer|not pick|busy|later|அப்புறம்|பிறகு கூப்பிட",
    "docket_given": r"டாக்கெட்|docket|complaint number|புகார் எண்",
}
HELP_SCHEMA = {"type": "object", "properties": {"situation": {"type": "string", "enum": SITUATIONS}}, "required": ["situation"]}

SIT_TEXT = {  # simple explanation + next step (fixed text; the task wording comes from claim_rules.json)
    "not_insured": ("சரி. காப்பீடு இல்லை என்றால், அரசு சேதக் கணக்கெடுப்பு வழியாக நிவாரணம் கேட்கலாம். பட்டியலைப் புதுப்பித்தேன்.",
                    "OK. If you are not insured, you can still ask for state relief through the government damage survey. I updated your list."),
    "bring_documents": ("சரி. அவர்கள் கேட்ட ஆவணங்களைக் கொண்டு செல்லுங்கள். பட்டியலில் சேர்த்தேன்.",
                        "OK. Take the documents they asked for. I added it to your list."),
    "surveyor_coming": ("நல்லது. ஆய்வாளர் வரும் நாளில் வயலில் இருங்கள். சேதமான பயிரை அப்படியே வையுங்கள்.",
                        "Good. Be at the field on the day the surveyor comes. Keep the damaged crop as it is."),
    "below_33": ("அதிகாரப்பூர்வ கணக்கெடுப்பு முடிவுதான் இறுதி. காப்பீடு செய்திருந்தால், காப்பீட்டு கோரிக்கையைத் தொடருங்கள். சந்தேகம் இருந்தால் உதவி வேளாண் அலுவலரிடம் கேளுங்கள்.",
                 "The official survey decides. If you are insured, continue your insurance claim. If in doubt, ask the Assistant Agriculture Officer."),
    "no_answer": ("பரவாயில்லை. இன்று பிறகு மீண்டும் அழையுங்கள். பட்டியலில் சேர்த்தேன்.", "No problem. Call again later today. I added it to your list."),
    "docket_given": ("நல்லது. டாக்கெட் எண்ணை கீழே உள்ள பெட்டியில் எழுதி வையுங்கள்.", "Good. Write the docket number in the box below."),
    "unknown": ("எனக்கு உறுதியாகத் தெரியவில்லை. உதவி வேளாண் அலுவலரிடம் கேளுங்கள். பட்டியலில் சேர்த்தேன்.",
                "I am not sure. Please ask the Assistant Agriculture Officer. I added it to your list."),
}


def classify_help(text: str) -> str:
    for k, rx in SIT_WORDS.items():
        if re.search(rx, text, re.I):
            return k
    try:
        j = llm.chat_json([{"role": "system", "content": "A farmer tells what an office (insurance helpline, bank, VAO, agriculture office) told them about a crop "
                                                         "damage claim. Pick the situation: not_insured, bring_documents, surveyor_coming, below_33 (damage below "
                                                         "33%), no_answer (nobody picked up the phone / told to call later), docket_given, unknown. "
                                                         "If the farmer did not understand, or it is unclear, answer unknown."},
                           {"role": "user", "content": text}], schema=HELP_SCHEMA)
        return j.get("situation") if j.get("situation") in SITUATIONS else "unknown"
    except Exception:
        return "unknown"


def _add_task(s, c, key, src, sort=-5):
    if s.exec(select(ClaimTask).where(ClaimTask.claim_id == c.id, ClaimTask.task_key == key, ClaimTask.status == "pending")).first():
        return None
    t = ClaimTask(claim_id=c.id, task_key=key, text=src["text_en"], text_ta=src["text_ta"], help_en=src.get("help_tips_en", ""),
                  help_ta=src.get("help_tips_ta", ""), kind=src.get("kind", "action"), sort=sort)
    s.add(t)
    return key


def help_update(cid, text, spoke=False) -> dict:
    """Allowed ops only (claim_rules.help_ops_allowed): add a task from the rules file, complete one, or edit (move to top)."""
    r = rules()
    allowed = set(r.get("help_ops_allowed", []))
    sit = classify_help(text)
    ops = []
    with Session(engine) as s:
        c = s.get(Claim, cid)
        if not c:
            raise KeyError("claim not found")
        add_msg(s, cid, "user", text, {"help": True, "spoke": spoke})
        tasks = {t.task_key: t for t in s.exec(select(ClaimTask).where(ClaimTask.claim_id == cid))}

        def add(key, from_help=True):
            src = (r.get("help_add_tasks", {}) if from_help else r.get("tasks", {})).get(key)
            if "add" in allowed and src and _add_task(s, c, key, src):
                ops.append({"op": "add", "task": key})

        def complete(key):
            t = tasks.get(key)
            if "complete" in allowed and t and t.status != "done":
                t.status, t.completed_at = "done", clock.now(); s.add(t); ops.append({"op": "complete", "task": key})

        def to_top(key):
            t = tasks.get(key)
            if "edit" in allowed and t and t.status != "done":
                t.sort = -10; s.add(t); ops.append({"op": "edit", "task": key})

        if sit == "not_insured":
            c.insured, c.path = "no", "not_insured"
            for k in ("call_14447", "late_written", "inform_bank", "surveyor_visit", "call_again"):
                complete(k)   # not needed without insurance (shown as done with today's date)
            for k in r.get("paths", {}).get("not_insured", []):
                add(k, from_help=False)
        elif sit == "bring_documents":
            add("bring_adangal"); to_top("documents")
        elif sit == "surveyor_coming":
            add("surveyor_visit", from_help=False); to_top("surveyor_visit"); to_top("keep_photos")
        elif sit == "below_33":
            to_top("inform_aao"); add("ask_aao")
        elif sit == "no_answer":
            add("call_again")
        elif sit == "docket_given":
            complete("call_14447")
            m = re.search(r"[A-Za-z]*\d[\w/-]{3,}", text)
            if m:
                c.docket_no = m.group(0)
        else:
            add("ask_aao")
        s.add(c); s.commit()
        reply = L(SIT_TEXT[sit], c.lang)
        m = add_msg(s, cid, "assistant", reply, {"help": True, "situation": sit, "ops": ops})
        return {"situation": sit, "ops": ops, "reply": reply, "message_id": m.id, "lang": c.lang}


# ---------------------------------------------------------------- reminders (scheduler)
def reminders():
    """Yellow alert on My Farm for claims with pending tasks: hours left to inform insurance."""
    now = clock.now()
    with Session(engine) as s:
        for c in s.exec(select(Claim).where(Claim.status == "todo")):
            pend = s.exec(select(ClaimTask).where(ClaimTask.claim_id == c.id, ClaimTask.status == "pending")).all()
            if not pend:
                continue
            dl = deadline(c)
            hours = int((dl - now).total_seconds() // 3600) if dl and dl > now else None
            key = f"claim:{c.id}:{now.date()}"
            if s.exec(select(Alert).where(Alert.dedupe_key == key)).first():
                continue
            ta = (f"பயிர் இழப்பீடு: இன்னும் {len(pend)} வேலை பாக்கி." + (f" காப்பீட்டுக்குத் தெரிவிக்க {hours} மணி நேரம் உள்ளது." if hours is not None else ""))
            en = (f"Crop loss claim: {len(pend)} tasks pending." + (f" {hours} hours left to inform insurance." if hours is not None else ""))
            s.add(Alert(level="yellow", type="claim_reminder", text_key="claim_reminder", for_date=now.date(), dedupe_key=key,
                        data_json=json.dumps({"claim_id": c.id, "text": {"ta": ta, "en": en}}, ensure_ascii=False)))
            s.commit()
