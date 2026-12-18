"""Crop health follow-ups (R2-5).

After each Ask answer a strict-JSON classifier (temperature 0) decides whether the farmer described a crop problem.
If yes, a follow-up is stored and, 2 days later on the demo clock, My Farm shows "How is the crop now?".
Ask itself never reads My Farm data: the follow-up only carries the problem words from the Ask chat.
"""
import json, logging, re, threading
from datetime import timedelta
from sqlmodel import Session, select
from .. import clock, refdata
from ..db import engine
from ..models.tables import Followup, Message
from ..texts import T

log = logging.getLogger("followups")
DUE_DAYS = 2
SKIP_TYPES = {"price"}  # mandi price questions can never be a crop problem: no need to ask the model

SCHEMA = {
    "type": "object",
    "properties": {
        "is_crop_problem": {"type": "boolean"},
        "crop": {"type": ["string", "null"]},
        "problem_summary_ta": {"type": "string"},
        "problem_summary_en": {"type": "string"},
    },
    "required": ["is_crop_problem", "crop", "problem_summary_ta", "problem_summary_en"],
}
PROMPT = (
    "You read a farmer's question and decide if it reports a PROBLEM seen on their own crop: pests, insects, worms, "
    "disease, spots, yellowing, drying, wilting, rot, damage, poor growth. General questions are NOT problems: prices, "
    "government schemes, weather, when or how to sow, fertiliser schedule, how much fertiliser to buy, greetings.\n"
    "Reply with JSON only: is_crop_problem (true/false); crop (English crop name, or null); "
    "problem_summary_ta (2-4 word Tamil noun phrase, e.g. \"இலைப் புள்ளிகள்\"); "
    "problem_summary_en (2-4 word lowercase English noun phrase, e.g. \"leaf spots\"). Never write numbers."
)


def classify(question: str, topic: str | None = None) -> dict:
    from ..ai import llm
    msgs = [{"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Farmer's words: {question}\nTopic found by the app: {topic or 'unknown'}"}]
    out = llm.chat_json(msgs, temperature=0, schema=SCHEMA) or {}
    return {"is_crop_problem": bool(out.get("is_crop_problem")), "crop": out.get("crop"),
            "problem_summary_ta": out.get("problem_summary_ta") or "", "problem_summary_en": out.get("problem_summary_en") or ""}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[0-9௦-௯]+", "", s or "")).strip(" .,:;-")[:60]  # no numbers ever come from the model


def crop_id_for(word: str | None, fallback: str | None = None) -> str | None:
    for w in (fallback, word):
        if not w:
            continue
        lw = w.strip().lower()
        for c in refdata.rows("crops"):
            names = [c["crop_id"], c["name_en"], c["name_ta"], *(c.get("aliases") or [])]
            if any(lw == str(n).lower() or (len(lw) > 3 and lw in str(n).lower()) for n in names):
                return "paddy" if c["crop_id"] == "paddy_samba" else c["crop_id"]
        if lw in ("rice", "nel", "நெல்"):
            return "paddy"
    return (word or fallback or None)


def create_from_answer(chat_id: int, question: str, topic: str | None, crop_slot: str | None, classifier=None) -> int | None:
    """Run the classifier and store a follow-up if it is a crop problem. Returns the follow-up id (or None)."""
    if not question.strip() or topic in SKIP_TYPES:
        return None
    try:
        r = (classifier or classify)(question, topic)
    except Exception as e:  # Gemma down: no follow-up, never an error for the farmer
        log.warning("classifier failed: %s", e)
        return None
    if not r.get("is_crop_problem"):
        return None
    crop = crop_id_for(r.get("crop"), crop_slot)
    ta, en = _clean(r.get("problem_summary_ta")), _clean(r.get("problem_summary_en"))
    if not (ta or en):
        return None
    t0 = clock.now()
    with Session(engine) as s:
        dup = s.exec(select(Followup).where(Followup.chat_id == chat_id).where(Followup.crop == crop)
                     .where(Followup.created_at >= t0 - timedelta(days=DUE_DAYS))).first()
        if dup:  # same chat + crop within 2 days: keep the first one
            return None
        f = Followup(chat_id=chat_id, crop=crop, problem_summary_ta=ta or en, problem_summary_en=en or ta,
                     created_at=t0, due_at=t0 + timedelta(days=DUE_DAYS))
        s.add(f); s.commit(); s.refresh(f)
        log.info("follow-up %s for chat %s: %s / %s", f.id, chat_id, crop, en)
        return f.id


def after_answer_async(chat_id: int, question: str, topic: str | None, crop_slot: str | None):
    """Called when an Ask answer is finished; runs in the background so the answer is never slowed down."""
    threading.Thread(target=create_from_answer, args=(chat_id, question, topic, crop_slot), daemon=True).start()


def crop_names(crop):
    c = refdata.one("crops", crop_id=crop) if crop else None
    return (c["name_ta"], c["name_en"]) if c else (crop or "பயிர்", crop or "crop")


def view(f: Followup) -> dict:
    ta, en = crop_names(f.crop)
    days = max(DUE_DAYS, (clock.now().date() - f.created_at.date()).days)
    return {"id": f.id, "chat_id": f.chat_id, "crop": f.crop, "crop_ta": ta, "crop_en": en, "days": days, "status": f.status,
            "problem_ta": f.problem_summary_ta, "problem_en": f.problem_summary_en, "outcome": f.outcome}


def due() -> list[dict]:
    with Session(engine) as s:
        rows = s.exec(select(Followup).where(Followup.status.in_(("pending", "shown"))).where(Followup.due_at <= clock.now())
                      .order_by(Followup.due_at)).all()
        for f in rows:
            if f.status == "pending":
                f.status = "shown"; s.add(f)
        s.commit()
        return [view(f) for f in rows]


def dismiss(fid: int) -> bool:
    with Session(engine) as s:
        f = s.get(Followup, fid)
        if not f:
            return False
        f.status = "dismissed"; s.add(f); s.commit()
        return True


def reply(fid: int, outcome: str, lang: str) -> dict | None:
    """Farmer pressed Reply: mark answered, put the original problem back into the same Ask chat, add the fitting next step.
    Worse/same → ask for a photo and point to the officer / KVK (doses only ever come from the dose engine in Ask).
    Better → a short 'keep checking' note."""
    with Session(engine) as s:
        f = s.get(Followup, fid)
        if not f:
            return None
        f.status = "answered"; f.outcome = outcome; f.last_reply = outcome; s.add(f); s.commit()
        v = view(f)
        crop = v["crop_ta"] if lang == "ta" else v["crop_en"]
        problem = v["problem_ta"] if lang == "ta" else v["problem_en"]
        notice = T("bot.followup.notice", lang, days=v["days"], crop=crop, problem=problem)
        s.add(Message(chat_id=f.chat_id, role="assistant", text=notice, lang=lang, extra_json=json.dumps({"notice": True, "followup_id": f.id})))
        s.add(Message(chat_id=f.chat_id, role="user", text=T(f"bot.followup.said.{outcome}", lang), lang=lang))
        extra = {"followup_id": f.id}
        if outcome in ("worse", "same"):
            extra["photo_request"] = True
        s.add(Message(chat_id=f.chat_id, role="assistant", text=T(f"bot.followup.reply.{outcome}", lang), lang=lang,
                      extra_json=json.dumps(extra)))
        s.commit()
        return {**v, "status": "answered", "outcome": outcome}
