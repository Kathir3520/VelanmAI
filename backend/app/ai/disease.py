"""Plant disease diagnosis for Ask photos (Round 4). Several independent checks must agree; it never forces a name.

  1. photo quality (vision.quality: blur, size, light, leaf colour)                       → retake message
  2. three image models, all local:
       a. DINOv2-small nearest photos: field photos (PlantDoc, banana, cotton) + rice (Paddy Doctor index)
       b. PlantVillage classifier  rodynaemad/plant-disease-dinov2-small (38 lab classes; tomato, potato, maize, pepper …)
       c. crop leaf ViT            wambugu71/crop_leaf_diseases_vit (rice, maize, potato, wheat + "Invalid")
     → one score per label (data/disease/labels.csv), crop scores, "is this a plant?" signals
  3. Gemma vision (one call): is it a plant, which crop, what is visible, and which of the top candidates fits the
     documented symptoms (knowledge.json), with the signs that fit and the signs that do not
  4. gate (code): a final name only when the photo models and Gemma agree and the score is clear; otherwise
     "may be A or B — not sure" / "this crop or problem is not in our data" / "not a plant photo"
Knowledge (symptoms, causes, similar diseases, care, sources) comes only from data/disease/knowledge.json
(rice: data/pests.csv). Model scores are never shown as accuracy; the farmer sees "fairly sure" / "not sure".
"""
import csv, json, logging, threading
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image
from . import llm, vision
from .lazy import Lazy

log = logging.getLogger("disease")
ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "data" / "disease"
REFS = BASE / "refs"
TESTS = BASE / "test_sets"
MODELS = BASE / "models"
INDEX = ROOT / "data" / "indexes" / "disease_refs.npz"
RICE_INDEX = vision.INDEX

CROPS = ("rice", "tomato", "potato", "maize", "chilli", "banana", "cotton")
TOP_K = 7
# Gate (set from backend/scripts/eval_disease.py on held-out field photos — see PROGRESS.md):
#   368 held-out photos, image models only: 65 % pass this gate and 88 % of those are right (PlantDoc field photos: 39 % pass,
#   72 % right). The Gemma agreement check comes on top, so a confident answer needs both.
SCORE_MIN = 0.50       # fused score of the top label
MARGIN_MIN = 0.20      # lead over the second label
PLANT_SIM_MIN = 0.30   # nearest reference photo similarity below this = probably not a plant photo
UNSUPPORTED_SIM = 0.50 # below this (and the farmer did not name one of our crops) = crop / problem not in our data
STRICT_CROPS = {"tomato", "potato", "maize", "chilli"}
SURE_SCORE = 0.70      # "fairly sure" level; also the level at which a Gemma UNSURE does not block a rice / cotton / banana answer
WEAK_SIM = 0.65        # 5th percentile of the nearest-photo similarity for supported held-out photos (PlantDoc)


# ---------------------------------------------------------------- data
@lru_cache(maxsize=1)
def labels() -> dict:
    with open(BASE / "labels.csv", encoding="utf-8") as f:
        return {r["label_id"]: r for r in csv.DictReader(f)}


def _knowledge_file():
    p = BASE / "knowledge.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"diseases": {}, "_sources": {}}


@lru_cache(maxsize=1)
def _kb():
    return _knowledge_file()


@lru_cache(maxsize=1)
def _conditions():
    p = BASE / "conditions.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"conditions": {}, "_sources": {}}


COND = "cond:"   # prefix of non-disease problems (water, nutrients, ageing, insects chewing) in the vision check


def condition(cid: str) -> dict | None:
    """A common non-disease problem (data/disease/conditions.json), with its source."""
    c = (_conditions()["conditions"] or {}).get(cid.removeprefix(COND))
    if not c:
        return None
    return {**c, "id": cid.removeprefix(COND), "source": _conditions()["_sources"].get(c.get("source"), {})}


def available() -> bool:
    """The new pipeline is used only when its files exist (setup script + index); otherwise the old rice-only one."""
    return (BASE / "labels.csv").exists() and INDEX.exists() and (MODELS / "plantvillage_dinov2" / "model.safetensors").exists()


def knowledge(label: str) -> dict | None:
    """Everything the answer may say about one label, with its source (rice: from pests.csv)."""
    from .. import refdata
    kb = _kb()
    lab = labels().get(label)
    d = (kb["diseases"] or {}).get(label)
    if not lab or d is None:
        return None
    out = {"label": label, "crop": lab["crop"], "kind": lab["kind"], "name_en": lab["name_en"], "name_ta": lab["name_ta"]}
    if d.get("rice_from_pests"):
        p = refdata.one("pests", pest_id=d["rice_from_pests"]) or {}
        weather = p.get("favourable_weather")
        out.update(pathogen=d.get("pathogen"), symptoms=p.get("symptoms_en"), conditions="" if weather in (None, "None") else weather,
                   cultural=p.get("ipm_bio_options") or "", threshold="" if p.get("threshold_not_stated") else (p.get("threshold_text") or ""),
                   source={"title": "TNAU Rice Expert System (app data)", "url": p.get("source_url")}, verified=bool(p.get("_verified")),
                   pest_id=d["rice_from_pests"], similar=d.get("similar") or {})
        return out
    src = kb["_sources"].get(d.get("source"), {})
    out.update({k: d.get(k) for k in ("pathogen", "symptoms", "conditions", "cultural", "chemicals", "note")},
               similar=d.get("similar") or {}, healthy=bool(d.get("healthy")), source=src, verified=False)
    return out


# ---------------------------------------------------------------- models (loaded once, kept by Lazy)
def _load_classifier(name):
    def load():
        import torch
        from transformers import AutoImageProcessor, AutoModelForImageClassification
        path = str(MODELS / name)
        return AutoImageProcessor.from_pretrained(path), AutoModelForImageClassification.from_pretrained(path).eval()
    return load


PV = Lazy("disease-plantvillage", _load_classifier("plantvillage_dinov2"))
CV = Lazy("disease-cropvit", _load_classifier("crop_vit"))
_lock = threading.Lock()


def _classify(model: Lazy, im: Image.Image) -> dict:
    import torch
    proc, m = model.get()
    with torch.no_grad():
        p = torch.softmax(m(**proc(images=[im], return_tensors="pt")).logits[0], -1).numpy()
    return {m.config.id2label[i]: float(p[i]) for i in range(len(p))}


def _map(probs: dict, column: str):
    """Model class → our label. Classes of crops we do not support (apple, grape, wheat …) are summed as 'other'."""
    m = {}
    for lab_id, r in labels().items():
        for c in (r.get(column) or "").split("|"):
            if c.strip():
                m[c.strip()] = lab_id
    out, other = {}, 0.0
    for cls, p in probs.items():
        if cls in m:
            out[m[cls]] = out.get(m[cls], 0) + p
        elif cls != "Invalid":
            other += p
    return out, other


_idx = {}


def _index(path: Path, key: str):
    if not path.exists():
        return None
    mt = path.stat().st_mtime
    if _idx.get(key, {}).get("mtime") != mt:
        d = np.load(path, allow_pickle=False)
        _idx[key] = {"mtime": mt, "emb": d["emb"], "labels": d["labels"].tolist(), "paths": d["paths"].tolist()}
    return _idx[key]


def knn(q: np.ndarray):
    """Nearest reference photos over field photos + rice photos. Returns label votes, crop votes, top similarity."""
    rows = []
    for key, path, url in (("refs", INDEX, "/api/diseaserefs/"), ("rice", RICE_INDEX, "/api/refphotos/")):
        ix = _index(path, key)
        if not ix:
            continue
        sims = ix["emb"] @ q
        for i in np.argsort(-sims)[:TOP_K]:
            rows.append((float(sims[i]), ix["labels"][i], url + ix["paths"][i]))
    rows.sort(key=lambda r: -r[0])
    rows = rows[:TOP_K]
    votes, crops = {}, {}
    for s, lab, _ in rows:
        votes[lab] = votes.get(lab, 0) + s
        c = labels().get(lab, {}).get("crop", "?")
        crops[c] = crops.get(c, 0) + s
    tot = sum(votes.values()) or 1
    return ({k: v / tot for k, v in votes.items()}, {k: v / tot for k, v in crops.items()},
            rows[0][0] if rows else 0.0, [{"label": l, "sim": round(s, 3), "url": u} for s, l, u in rows])


def model_scores(im: Image.Image) -> dict:
    """All three image models → fused label scores (no Gemma). Also used by the evaluation script."""
    with _lock:   # one photo at a time: keeps memory flat on the 16 GB Mac
        q = vision.embed([im])[0]
        kv, kc, top_sim, neigh = knn(q)
        pv, pv_other = _map(_classify(PV, im), "pv_class")
        cvp = _classify(CV, im)
        cv, cv_other = _map(cvp, "cropvit_class")
    # each model votes only for the crops it was trained on; weights renormalised per label
    covers = {"pv": {labels()[l]["crop"] for l in labels() if labels()[l].get("pv_class")},
              "cv": {labels()[l]["crop"] for l in labels() if labels()[l].get("cropvit_class")}}
    fused = {}
    for lab, r in labels().items():
        parts = [(0.5, kv.get(lab, 0.0))]   # weights chosen on held-out photos (0.5/0.25/0.25 was best on PlantDoc field photos)
        if r["crop"] in covers["pv"]:
            parts.append((0.25, pv.get(lab, 0.0)))
        if r["crop"] in covers["cv"]:
            parts.append((0.25, cv.get(lab, 0.0)))
        w = sum(p[0] for p in parts)
        fused[lab] = sum(a * b for a, b in parts) / w
    tot = sum(fused.values()) or 1
    fused = {k: v / tot for k, v in sorted(fused.items(), key=lambda kv_: -kv_[1])}
    return {"fused": fused, "knn": kv, "knn_crops": kc, "top_sim": top_sim, "neighbours": neigh,
            "pv": pv, "pv_other": pv_other, "cv": cv, "cv_other": cv_other, "cv_invalid": cvp.get("Invalid", 0.0)}


# ---------------------------------------------------------------- Gemma vision check
CHECK_SCHEMA = {"type": "object", "properties": {
    "is_plant": {"type": "boolean"}, "crop": {"type": "string"}, "seen": {"type": "string"},
    "answer": {"type": "string"}, "fits": {"type": "string"}, "against": {"type": "string"}},
    "required": ["is_plant", "crop", "seen", "answer"]}


def vision_check(im: Image.Image, cands: list[str], crop_hint: str | None) -> dict:
    kb = [knowledge(c) for c in cands]
    lines = [f"- {k['label']}: {k['name_en']} ({k['crop']}). Signs: {k.get('symptoms') or 'green healthy leaf, no spots, streaks, curling or damage'}"
             for k in kb if k]
    lines += [f"- {COND}{cid}: {c['name_en']} (any crop; not an infection). Signs: {c['signs']}" for cid, c in (_conditions()["conditions"] or {}).items()]
    prompt = ("You are a plant pathologist checking a farmer's photo. Leaves often dry or yellow from water, nutrients or age, not only from disease.\n"
              "1) is_plant: true only if the photo shows a plant, leaf, stem, fruit or crop.\n"
              f"2) crop: the crop you see, one word in English (one of: {', '.join(CROPS)}, or 'other' if it is another plant, or 'unknown').\n"
              + (f"   The farmer says the crop is: {crop_hint}.\n" if crop_hint else "") +
              "3) seen: one short sentence describing the visible spots, colours, lesions, curling, insects or damage.\n"
              "4) answer: exactly one id from this list that matches what you see, or UNSURE if none clearly matches. "
              f"Choose a '{COND}' id ONLY when there are no distinct spots, lesions, streaks, rings, mould or curling — "
              "distinct spots or streaks mean an infection id or UNSURE:\n" + "\n".join(lines) +
              "\n5) fits: the visible signs that fit your answer; against: visible signs that do not fit or point to another id. Be brief. Do not guess.")
    try:
        m = llm.chat([{"role": "user", "content": prompt, "images": [vision.b64_jpeg(im)]}], fmt=CHECK_SCHEMA, temperature=0, timeout=90)
        out = json.loads(m.get("content") or "{}")
    except Exception as e:
        log.warning("disease vision check failed: %s", e)
        return {"is_plant": None, "crop": "unknown", "seen": "", "answer": "UNSURE", "error": str(e)[:120]}
    if out.get("answer") not in cands and not (str(out.get("answer", "")).startswith(COND) and condition(out["answer"])):
        out["answer"] = "UNSURE"
    out["crop"] = (out.get("crop") or "unknown").strip().lower()
    return out


# ---------------------------------------------------------------- full pipeline
def diagnose(path, crop_hint: str | None = None, use_llm: bool = True, check_quality: bool = True) -> dict:
    q = vision.quality(path, "ask")
    if check_quality and not q["ok"]:   # (the evaluation switches this off only for the 150 px banana dataset photos)
        return {"retake": True, "retake_text": vision.retake_text(q["problems"]), "quality": q, "status": "retake"}
    im = vision.open_image(path)
    ms = model_scores(im)
    fused = ms["fused"]
    hint = crop_hint if crop_hint in CROPS else None
    if hint:   # the farmer named the crop: only that crop's labels compete
        sub = {k: v for k, v in fused.items() if labels()[k]["crop"] == hint}
        tot = sum(sub.values()) or 1
        fused = {k: v / tot for k, v in sorted(sub.items(), key=lambda kv_: -kv_[1])}
    ranked = list(fused.items())
    cands = [k for k, _ in ranked[:3]]
    ver = vision_check(im, cands, hint) if use_llm else {"is_plant": None, "crop": "unknown", "seen": "", "answer": "UNSURE"}
    top, s1 = ranked[0]
    s2 = ranked[1][1] if len(ranked) > 1 else 0.0
    crop_models = max(ms["knn_crops"], key=ms["knn_crops"].get) if ms["knn_crops"] else None
    crop = hint or labels()[top]["crop"]   # the photo models (100 % right crop on banana, cotton, rice; 90 % PlantDoc) over Gemma's word
    base = {"retake": False, "quality": q, "seen": ver.get("seen", ""), "fits": ver.get("fits", ""), "against": ver.get("against", ""),
            "verifier": ver.get("answer"), "crop": crop, "crop_models": crop_models, "scores": [{"label": k, "score": round(v, 3)} for k, v in ranked[:4]],
            "top_sim": round(ms["top_sim"], 3), "neighbours": ms["neighbours"], "index_loaded": True, "engine": "disease"}
    # not a plant: Gemma says so, or nothing in our reference photos is even close (car 0.15, cup 0.10 on the test photos)
    if ver.get("is_plant") is False or ms["top_sim"] < PLANT_SIM_MIN:
        return {**base, "status": "not_plant", "final": None, "candidates": [], "matches": []}
    cond = ver.get("answer") if str(ver.get("answer", "")).startswith(COND) else None
    # a plant, but far from every reference photo of our 7 crops (held-out supported photos: 5th percentile 0.65;
    # a coconut leaf 0.42) → a crop or problem we have no data for. Gemma's crop word alone is not trusted (it said
    # "other" for clear cotton and tomato leaves in testing).
    if not hint and ms["top_sim"] < UNSUPPORTED_SIM and not cond:
        return {**base, "status": "unsupported", "final": None, "candidates": [], "matches": []}
    # Gemma must not contradict the photo models: it may agree or say UNSURE (it often says UNSURE on correct photos),
    # but if it picks another candidate or another of our crops, the answer becomes "not sure".
    # Field photos of tomato / potato / maize / chilli (PlantDoc) are hardest (70 % right among gate passes), so there Gemma
    # must agree explicitly; rice, cotton, banana pass at 86–100 % right, so an UNSURE from Gemma is allowed.
    strict = labels()[top]["crop"] in STRICT_CROPS
    # An UNSURE from Gemma is accepted only when the photo models are very clear (live test: a rice blast photo scored
    # 0.6 for bacterial leaf blight with Gemma UNSURE — that must stay "not sure").
    agree = not use_llm or ver.get("answer") == top or (ver.get("answer") == "UNSURE" and not strict and s1 >= SURE_SCORE)
    clear = s1 >= SCORE_MIN and (s1 - s2) >= MARGIN_MIN
    second = ranked[1][0] if len(ranked) > 1 else None
    if strict and second and second in ((knowledge(top) or {}).get("similar") or {}) and s1 < SURE_SCORE:
        clear = False   # field photo, and the runner-up is a documented look-alike (potato late blight scored 0.55 as early blight)
    crop_ok = hint or ver.get("crop") not in CROPS or ver["crop"] == labels()[top]["crop"]
    if agree and clear and crop_ok:
        final, status = top, "confident"
        cand = [top] + [k for k, _ in ranked[1:3] if labels()[k]["crop"] == labels()[top]["crop"] and fused[k] >= 0.1]
    elif cond and not (clear and ms["top_sim"] >= WEAK_SIM and labels()[top]["kind"] != "healthy"):
        # Gemma sees a non-disease problem (drying, yellowing, insect holes …) and the photo models do NOT clearly point to a
        # disease: say that, "likely" only. (When the models clearly point to a disease, Gemma's pick only makes it "not sure":
        # in testing it called real brown spot "old leaves" and blast "waterlogging".)
        alt = top if (s1 >= 0.35 and ms["top_sim"] >= WEAK_SIM and labels()[top]["kind"] != "healthy") else None
        base["crop_certain"] = bool(hint) or ver.get("crop") == labels()[top]["crop"]
        return {**base, "status": "condition", "final": None, "condition": cond.removeprefix(COND),
                "candidates": [{"pest_id": alt}] if alt else [], "matches": []}
    else:
        final, status = None, "uncertain"
        same = lambda k: labels()[k]["crop"] == labels()[top]["crop"]   # "may be A or B": both of the same crop
        cand = list(dict.fromkeys([top] + ([ver["answer"]] if ver.get("answer") in fused and same(ver["answer"]) else [])
                                  + [k for k, _ in ranked[1:] if same(k)][:1]))[:2]
    if cond and not final:
        base["condition"] = cond.removeprefix(COND)   # "not sure" answer also mentions the non-disease possibility
    show = final or cand[0]
    matches = [n for n in ms["neighbours"] if n["label"] == show][:3]
    # the crop line is shown only when the photo models and Gemma do not disagree about the crop
    base["crop_certain"] = bool(hint) or bool(final) or ver.get("crop") == labels()[top]["crop"]
    # weak match and the crop is not clear: do not list diseases of a crop that may not be in the photo (a withered
    # maple leaf was "may be cotton bacterial blight or jassid") — say we cannot identify it
    if not final and not base["crop_certain"] and ms["top_sim"] < WEAK_SIM:
        return {**base, "status": "unsupported", "final": None, "candidates": [], "matches": []}
    base["gemma_agrees"] = ver.get("answer") == top
    return {**base, "status": status, "final": final, "candidates": [{"pest_id": c} for c in cand],
            "confidence_level": "fairly_sure" if final and s1 >= SURE_SCORE else ("likely" if final else "not_sure"),
            "matches": [{"url": n["url"], "label": n["label"]} for n in matches]}


# ---------------------------------------------------------------- the crop the farmer names in the message (Tamil / Tanglish / English)
CROP_WORDS = {
    "rice": ("நெல்", "அரிசி", "paddy", "rice", "nel"), "tomato": ("தக்காளி", "tomato", "thakkali", "takkali"),
    "potato": ("உருளை", "potato", "urulai"), "maize": ("மக்காச்சோள", "சோளம்", "maize", "corn", "makka"),
    "chilli": ("மிளகாய்", "குடைமிளகாய்", "chilli", "chili", "capsicum", "pepper", "milagai", "molagai"),
    "banana": ("வாழை", "banana", "vazhai", "vaazhai", "valai"), "cotton": ("பருத்தி", "cotton", "paruthi"),
}


def crop_from_text(text: str) -> str | None:
    import re
    t = (text or "").lower()
    for crop, words in CROP_WORDS.items():
        for w in words:
            if re.search(r"[\u0B80-\u0BFF]", w):
                if w in text:
                    return crop
            elif re.search(rf"\b{w}", t):
                return crop
    return None


# ---------------------------------------------------------------- background job (the chat keeps sending voice clips while it runs)
_jobs = {}


def _for_chat(image_id, hint):
    d = diagnose(vision._photo_path(image_id), hint)
    if not d.get("retake"):
        try:
            vision.save_diagnosis(image_id, d)
        except Exception as e:
            log.warning("save diagnosis: %s", e)
    return d


def start(image_id, hint=None):
    key = (image_id, hint)
    if key not in _jobs:
        _jobs[key] = vision._bg.submit(_for_chat, image_id, hint)
    return _jobs[key]


def result(image_id, hint=None, timeout=150):
    try:
        return start(image_id, hint).result(timeout=timeout)
    finally:
        _jobs.pop((image_id, hint), None)
