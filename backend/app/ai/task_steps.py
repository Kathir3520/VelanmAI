"""Step-by-step "how to do this task" for the My Farm day planner (owner's request after Round 3).

Gemma writes 3-6 practical steps from the task's own data (calendar row, amounts for the farmer's acres, stage,
weather to avoid, pest signs / threshold / bio options) plus the matching TNAU knowledge pages.
Code then checks every step (same safety rules as Ask):
  - a number that is not in the facts → the step is dropped (number guard, Tamil number words included);
  - a pesticide name that is not in the task's facts → dropped (doses only come from the dose card);
  - "bottle cap" measuring advice → dropped.
Too few steps left, or Gemma fails → steps written by code from the data (never an empty card).
The result is saved in AppState (key/value table), so the next tap is instant. Demo reset clears it.
"""
import hashlib, json, logging, re, threading
from sqlmodel import Session
from .. import refdata
from ..db import engine
from ..models.tables import AppState
from ..texts import T
from . import guards, interpreter, llm, rag

log = logging.getLogger("task_steps")
MIN_STEPS, MAX_STEPS = 2, 6
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
SCHEMA = {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "string"}}}, "required": ["steps"]}


def facts_for(task: dict, crop: dict, acres: float, method: str) -> dict:
    """Everything Gemma may use. `task` is services.farm.task_view(); amounts there are already for the farmer's acres."""
    f = {"crop": crop.get("name_en"), "crop_ta": crop.get("name_ta"), "variety": crop.get("variety"), "acres": acres,
         "method": method, "task_en": task["text_en"], "task_ta": task["text_ta"],
         "stage": task.get("stage_en") or task.get("stage"), "day_after_sowing": task.get("day"),
         "weather_to_avoid": task.get("weather_condition") if task.get("weather_condition") not in (None, "", "none") else None,
         "is_field_check": bool(task.get("is_check")),
         "amounts_for_this_field": [{"name": i["name_en"], "name_ta": i["name_ta"], "qty": i["qty"], "unit": i["unit"],
                                     **({"bags": i["bags"], "bag_kg": i.get("bag_kg")} if i.get("bags") else {})} for i in task.get("inputs") or []]}
    p = task.get("pest")
    if p:
        f["pest"] = {k: p.get(k) for k in ("name_en", "name_ta", "symptoms_en", "symptoms_ta", "threshold_en", "threshold_ta", "ipm_en", "ipm_ta")}
    hits = rag.search(f"{task['text_en']} {crop.get('name_en', '')}", k=6, crop=crop.get("crop_id"), pest_id=(p or {}).get("pest_id"))
    f["knowledge"] = [{"title": h["title"], "text": (h.get("text_en") or "")[:900]} for h in hits if _fits(h, p)][:2]
    return f


def _fits(hit: dict, pest: dict | None) -> bool:
    """Only pages about THIS task: a pest check gets its own pest's pages; other tasks never get pest pages
    (a weeding task once got the brown planthopper page, and Gemma wrote spraying steps from it)."""
    if hit.get("kind") not in ("knowledge", "contingency", "pest") or hit["id"].startswith("claim"):
        return False
    is_pest_page = hit.get("kind") == "pest" or hit["id"].startswith("pest_")
    if not pest:
        return not is_pest_page
    pid = pest["pest_id"].replace("_", "")
    return hit.get("pest_id") == pest["pest_id"] or pid in hit["id"].replace("_", "")


def prompt(facts: dict, lang: str) -> list[dict]:
    lang_rule = ("Write every step in simple spoken Tamil (Tamil script), the way a village agriculture officer explains it. "
                 "Farm words like urea, DAP, tank, acre may stay as they are." if lang == "ta" else "Write every step in simple, plain English.")
    sys = "\n".join([
        "You are a Tamil Nadu agricultural extension officer (TNAU style). A farmer taps one task in their crop plan and asks how to do it.",
        lang_rule,
        f"Write {MIN_STEPS + 1} to {MAX_STEPS} practical steps in the order the farmer does them: get ready, do the work, check it, after the work.",
        "Each step is one short sentence (max 18 words), starts with an action verb, and has no numbering, headings or bold.",
        "Describe ONLY this task. Do not add steps that belong to other tasks: no pest checks, sprays or weedkillers in a fertiliser, "
        "weeding, water or transplanting task.",
        "Use only proper, recognised farming practice, for example: fertilisers such as urea, DAP and potash are spread by hand as dry "
        "granules evenly over the field (never dissolved in water); hand weeding means pulling the weeds by hand or with a rotary weeder "
        "and pressing them into the mud between the rows.",
        "Every number (kg, bags, cm, days, %, litres) MUST be copied from FACTS; "
        "if FACTS have no number for something, describe it without a number. Never invent an amount.",
        "Never name a pesticide or give a spray dose. For a field check: explain how to walk the field and what to look for, "
        "and say to act only when the threshold in FACTS is reached, with the non-chemical option first.",
        "If weather_to_avoid is given, include one step about the weather (no_rain_24h = no rain for a day, no_heavy_rain = no heavy rain, "
        "humid_* = watch more closely in humid weather).",
        "Never tell the farmer to measure with a bottle cap.",
        'Reply as JSON: {"steps": ["...", "..."]}',
    ])
    return [{"role": "system", "content": sys},
            {"role": "user", "content": "FACTS (JSON):\n" + json.dumps(facts, ensure_ascii=False, default=str)[:6000]}]


def _known_chemicals():
    out = []
    for r in refdata.rows("pesticide_use"):
        out.append(r["chemical"].lower())
        if r.get("chemical_ta"):
            out.append(r["chemical_ta"].split(" (")[0].strip())
    return [c for c in out if len(c) >= 4]


# Chemical sprays are never part of these steps (a pest check ends with "act only at the threshold"; doses only come from
# the dose card after "Problem found"). Tamil தெளி also means scattering fertiliser by hand, so it counts as spraying only in a field check.
SPRAY_RX = re.compile(r"spray|herbicide|weedicide|weedkiller|pesticide|insecticide|fungicide|களைக்கொல்லி|பூச்சிக்கொல்லி|பூஞ்சைக்கொல்லி|மருந்து", re.I)
SPRAY_TA_RX = re.compile(r"தெளி")
DISSOLVE_RX = re.compile(r"dissolv|\b(mix|stir)\w*\b[^.]*\bwater\b|\bin water\b|கரைத்து|கரைக்க|கரையும்|கலந்து[^.]*(தண்ணீ|நீரி)", re.I)


def wrong_method(step: str, facts: dict) -> bool:
    if SPRAY_RX.search(step) or (facts.get("is_field_check") and SPRAY_TA_RX.search(step)):
        return True
    fert = any(i.get("bags") for i in facts.get("amounts_for_this_field") or [])  # fertiliser amounts come in bags
    return fert and bool(DISSOLVE_RX.search(step))


def check(step: str, allowed: set, facts_text: str, facts: dict | None = None) -> bool:
    """True when a step is safe to show."""
    if not step or len(step) < 4:
        return False
    if facts is not None and wrong_method(step, facts):
        return False
    if guards.bad_numbers(interpreter.words_to_digits(step + " "), allowed) or guards.unsafe_phrases(step):
        return False
    low, facts_low = step.lower(), facts_text.lower()
    for c in _known_chemicals():
        if c in low and c not in facts_low:  # a pesticide this task's data does not mention
            return False
    m = CHEM_NAME.search(step)
    if m and m.group(1).lower() not in facts_low:  # looks like an unknown chemical name (…phos, …zole)
        return False
    return True


# Narrower than interpreter.CHEM_WORD: endings like -ate / -ram / -cide also match normal words (separate, irrigate, pesticide).
CHEM_NAME = re.compile(r"\b([a-z]{3,}(?:phos|fos|thrin|zole|carb|prid|xam|zeb))\b", re.I)


def clean(steps) -> list[str]:
    out = []
    for s in steps if isinstance(steps, list) else []:
        s = re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", str(s)).strip()  # Gemma sometimes numbers the steps itself
        s = re.sub(r"\s{2,}", " ", s.replace("**", ""))
        if s:
            out.append(s if s[-1] in ".?!" else s + ".")
    return out


def fallback(task: dict, lang: str) -> list[str]:
    """Written by code from the data only (when Gemma fails or too few steps pass the checks)."""
    ta = lang == "ta"
    out = [task["text_ta"] if ta else task["text_en"]]
    for i in task.get("inputs") or []:
        unit = T(f"bot.unit.{i['unit']}", lang) if i["unit"] in ("kg", "g", "t", "ml") else i["unit"]
        qty = f"{i['qty']} {unit}" + (f" ({i['bags']} {T('bot.unit.bags', lang)})" if i.get("bags") else "")
        out.append(T("bot.steps.amount", lang, name=i["name_ta"] if ta else i["name_en"], qty=qty))
    if task.get("weather_condition") in ("no_rain_24h", "no_rain_48h", "no_heavy_rain"):
        out.append(T("bot.steps.noRain", lang))
    p = task.get("pest")
    if p:
        sym = (p.get("symptoms_ta") if ta else None) or p.get("symptoms_en")
        thr = (p.get("threshold_ta") if ta else None) or p.get("threshold_en")
        ipm = (p.get("ipm_ta") if ta else None) or p.get("ipm_en")
        if sym:
            out.append(T("bot.ask.symptomsAre", lang, text=sym))
        out.append(T("bot.ask.chemOnlyIf", lang, text=thr) if thr and not p.get("threshold_not_stated") else T("bot.ask.thresholdNotStated", lang))
        if ipm:
            out.append(T("bot.ask.ipmFirst", lang, text=ipm))
    return [s if s.rstrip()[-1:] in ".?!" else s.rstrip() + "." for s in out if s]


def _cache_key(facts: dict, lang: str) -> str:
    h = hashlib.sha1(json.dumps(facts, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
    return f"steps:{VERSION}:{lang}:{h}"


VERSION = "v2"  # change when the prompt or the checks change, so old saved steps are not shown again


def _lock(key):
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def steps_for(task: dict, crop: dict, acres: float, method: str, lang: str) -> dict:
    lang = "ta" if lang == "ta" else "en"
    facts = facts_for(task, crop, acres, method)
    key = _cache_key(facts, lang)
    with _lock(key):  # two taps on the same task: Gemma runs once
        with Session(engine) as s:
            row = s.get(AppState, key)
            if row:
                return {**json.loads(row.value), "cached": True}
        facts_text = json.dumps(facts, ensure_ascii=False, default=str)
        allowed = guards.allowed_numbers(facts, [])
        steps, by_ai = [], False
        try:
            out = llm.chat_json(prompt(facts, lang), temperature=0.1, schema=SCHEMA)
            got = clean(out.get("steps"))
            steps = [x for x in got if check(x, allowed, facts_text, facts)][:MAX_STEPS]
            if len(got) != len(steps):
                log.info("task steps: %d of %d steps dropped by the checks", len(got) - len(steps), len(got))
            by_ai = len(steps) >= MIN_STEPS
        except Exception as e:
            log.warning("task steps: gemma failed: %s", e)
        if not by_ai:
            steps = fallback(task, lang)
        res = {"steps": steps, "ai": by_ai, "lang": lang,
               "sources": [{"url": task.get("source_url"), "verified": bool(task.get("verified")), "sample": bool(task.get("sample"))}]}
        if by_ai:  # code-written fallback is not saved: the next tap tries Gemma again
            with Session(engine) as s:
                s.add(AppState(key=key, value=json.dumps(res, ensure_ascii=False))); s.commit()
        return {**res, "cached": False}
