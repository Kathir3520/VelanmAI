"""Photos (section 6.4): quality check → DINOv2 match against verified Paddy Doctor photos → Gemma vision double-check → confidence gate.
Also reads pesticide labels. The AI never decides alone: a final answer needs photo match + vision check to agree."""
import base64, io, json, logging, re
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from .. import refdata
from ..config import settings
from . import llm
from .lazy import Lazy

log = logging.getLogger("vision")
ROOT = Path(__file__).resolve().parents[3]
REF_DIR = ROOT / "data" / "paddy_doctor"
INDEX = ROOT / "data" / "indexes" / "photos.npz"

MIN_SIDE = 300            # pixels
BLUR_MIN = 60.0           # Laplacian variance below this = blurry
PLANT_MIN = 0.15          # share of leaf-coloured pixels
SIM_MIN = 0.55            # top cosine similarity needed for a confident match (tune with eval_photos.py)
TOP_K = 5
VOTE_MIN = 0.8            # share of the top-5 neighbour vote needed (4 of 5 agree); weaker → "not sure, ask the officer".
                          # Held-out Paddy Doctor test: 76/100 confident, 3 of them wrong (see PROGRESS.md)


# ---------------------------------------------------------------- loading
def open_image(path) -> Image.Image:
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)  # phone photos are often stored sideways
    return im.convert("RGB")


def b64_jpeg(im: Image.Image, side=896) -> str:
    im = im.copy(); im.thumbnail((side, side))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- 1. quality check (plain code)
def quality(path, purpose="ask") -> dict:
    im = open_image(path)
    w, h = im.size
    small = im.copy(); small.thumbnail((512, 512))
    g = np.asarray(small.convert("L"), dtype=np.float32)
    lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    blur = float(lap.var())
    hsv = np.asarray(small.convert("HSV"), dtype=np.float32) / 255.0
    hue, sat, val = hsv[..., 0] * 360, hsv[..., 1], hsv[..., 2]
    # leaf colours: yellow-green to green, plus brown/yellow diseased tissue (hue 20–170, not grey, not black)
    plant = float(((hue > 20) & (hue < 170) & (sat > 0.18) & (val > 0.15)).mean())
    bright = float(val.mean())
    problems = []
    if min(w, h) < MIN_SIDE:
        problems.append("small")
    if blur < BLUR_MIN:
        problems.append("blurry")
    if bright < 0.15:
        problems.append("dark")
    if purpose == "ask" and plant < PLANT_MIN:
        problems.append("no_leaf")
    return {"ok": not problems, "problems": problems, "blur": round(blur, 1), "plant_share": round(plant, 2),
            "brightness": round(bright, 2), "width": w, "height": h}


RETAKE_KEYS = ("blurry", "small", "dark", "no_leaf")  # sentences: ta.json / en.json -> bot.photo.*


def retake_text(problems):
    from ..texts import T
    p = problems[0] if problems and problems[0] in RETAKE_KEYS else "blurry"
    return {"ta": T(f"bot.photo.{p}", "ta"), "en": T(f"bot.photo.{p}", "en")}


# ---------------------------------------------------------------- 2. DINOv2 photo matching
def _load_dino():
    import torch
    from transformers import AutoImageProcessor, AutoModel
    proc = AutoImageProcessor.from_pretrained(settings.vision_embed_model)
    model = AutoModel.from_pretrained(settings.vision_embed_model).eval()
    torch.set_num_threads(4)
    return proc, model


DINO = Lazy("dinov2", _load_dino)


def embed(images) -> np.ndarray:
    import torch
    proc, model = DINO.get()
    with torch.no_grad():
        out = model(**proc(images=images, return_tensors="pt"))
    v = out.last_hidden_state[:, 0].numpy()  # CLS token
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def label_to_pest():
    """Paddy Doctor folder name → our pest_id (from pests.csv paddy_doctor_label)."""
    from ..refadapt import HEALTHY_LABEL
    m = {r["paddy_doctor_label"]: r["pest_id"] for r in refdata.rows("pests") if r.get("paddy_doctor_label")}
    m.setdefault(HEALTHY_LABEL, "healthy")   # Paddy Doctor "normal" folder = healthy leaf
    return m


_index_cache = {}


def load_index():
    if not INDEX.exists():
        return None
    mt = INDEX.stat().st_mtime
    if _index_cache.get("mtime") != mt:
        d = np.load(INDEX, allow_pickle=False)
        _index_cache.update(mtime=mt, emb=d["emb"], labels=d["labels"].tolist(), paths=d["paths"].tolist())
    return _index_cache


def index_status():
    idx = load_index()
    if not idx:
        return {"loaded": False, "images": 0, "classes": []}
    return {"loaded": True, "images": len(idx["labels"]), "classes": sorted(set(idx["labels"]))}


def retrieve(im: Image.Image):
    """Top-5 cosine neighbours → similarity-weighted vote per pest."""
    idx = load_index()
    if not idx:
        return None
    q = embed([im])[0]
    sims = idx["emb"] @ q
    top = np.argsort(-sims)[:TOP_K]
    votes = {}
    for i in top:
        votes[idx["labels"][i]] = votes.get(idx["labels"][i], 0) + float(sims[i])
    total = sum(votes.values()) or 1
    ranked = sorted(votes.items(), key=lambda kv: -kv[1])
    neighbours = [{"pest_id": idx["labels"][i], "sim": round(float(sims[i]), 3), "path": idx["paths"][i]} for i in top]
    return {"ranked": [{"pest_id": p, "score": round(v / total, 3)} for p, v in ranked],
            "top_sim": round(float(sims[top[0]]), 3), "neighbours": neighbours}


def ref_photos(pest_id, n=3, neighbours=None):
    """Verified reference photos to show: nearest neighbours of that label first, then any of that label."""
    idx = load_index()
    if not idx:
        return []
    paths = [x["path"] for x in (neighbours or []) if x["pest_id"] == pest_id]
    for lab, p in zip(idx["labels"], idx["paths"]):
        if len(paths) >= n:
            break
        if lab == pest_id and p not in paths:
            paths.append(p)
    return [{"url": f"/api/refphotos/{p}", "label": pest_id} for p in paths[:n]]


# ---------------------------------------------------------------- 3. Gemma vision double-check
VERIFY_SCHEMA = {"type": "object", "properties": {
    "seen": {"type": "string"}, "answer": {"type": "string"}, "reason": {"type": "string"}}, "required": ["seen", "answer"]}


def verify(im: Image.Image, candidates: list[str]) -> dict:
    pests = {r["pest_id"]: r for r in refdata.rows("pests")}
    lines = [f"- {c}: {pests[c]['name_en']}. Signs: {pests[c].get('symptoms_en', '')}" for c in candidates if c in pests]
    if "healthy" in candidates:
        lines.append("- healthy: green healthy leaf, no spots, streaks, drying or damage")
    prompt = ("You check a photo of a paddy (rice) plant for a farmer. Possible problems:\n" + "\n".join(lines) +
              "\nReply JSON: seen = one short sentence describing what is visible on the leaf/plant; "
              "answer = exactly one id from the list above, or UNSURE if the photo does not clearly match one of them. "
              "Do not guess: if unsure, answer UNSURE.")
    try:
        m = llm.chat([{"role": "user", "content": prompt, "images": [b64_jpeg(im)]}], fmt=VERIFY_SCHEMA, temperature=0)
        out = json.loads(m.get("content") or "{}")
    except Exception as e:
        log.warning("vision verify failed: %s", e)
        return {"answer": "UNSURE", "seen": "", "error": str(e)[:120]}
    if out.get("answer") not in candidates:
        out["answer"] = "UNSURE"
    return out


def crop_candidates(crop):
    return [r["pest_id"] for r in refdata.rows("pests") if r.get("crop_id") in (crop, None, "") or not crop]


def diagnose(path, crop="paddy") -> dict:
    """Full pipeline; returns what the agent and the UI need."""
    q = quality(path, "ask")
    if not q["ok"]:
        return {"retake": True, "retake_text": retake_text(q["problems"]), "quality": q}
    im = open_image(path)
    ret = retrieve(im)
    if ret:
        cands = [x["pest_id"] for x in ret["ranked"][:3]]
    else:  # photo matching data not loaded: the vision model may only describe; it can never give a final answer alone
        cands = crop_candidates(crop)
    ver = verify(im, cands)
    top = ret["ranked"][0]["pest_id"] if ret else None
    agree = bool(ret) and ver["answer"] == top and ret["top_sim"] >= SIM_MIN and ret["ranked"][0]["score"] >= VOTE_MIN
    if agree:
        final, conf = top, ret["ranked"][0]["score"]
        candidates = [top]
    elif ret and ver["answer"] in cands and ver["answer"] != "UNSURE":
        final, conf = None, 0.0     # disagree → show top 2
        candidates = list(dict.fromkeys([top, ver["answer"]]))[:2]
    elif ret:
        final, conf = None, 0.0
        candidates = cands[:2]
    else:
        final, conf = None, 0.0
        candidates = [ver["answer"]] if ver["answer"] != "UNSURE" else []
    matches = ref_photos(final or (candidates[0] if candidates else None), 3, ret["neighbours"] if ret else None) if (ret and (final or candidates)) else []
    return {"retake": False, "quality": q, "final": final, "confidence": round(conf, 2),
            "candidates": [{"pest_id": c} for c in candidates if c], "matches": matches, "seen": ver.get("seen", ""),
            "verifier": ver.get("answer"), "retrieval": ret["ranked"][:3] if ret else None,
            "top_sim": ret["top_sim"] if ret else None, "index_loaded": bool(ret)}


# ---------------------------------------------------------------- label reader
LABEL_SCHEMA = {"type": "object", "properties": {
    "readable": {"type": "boolean"}, "product_name": {"type": "string"}, "chemical": {"type": "string"},
    "strength": {"type": "string"}, "formulation": {"type": "string"}}, "required": ["readable", "chemical"]}


def read_label(path) -> dict:
    q = quality(path, "label")
    if "blurry" in q["problems"] or "dark" in q["problems"]:
        return {"readable": False, "quality": q}
    im = open_image(path)
    prompt = ("This is a photo of a pesticide / fungicide bottle or packet. Read the label. Reply JSON: readable (false if you cannot read "
              "the active ingredient), product_name (brand), chemical (the active ingredient / technical name exactly as printed), "
              "strength (e.g. 18.5%), formulation (e.g. SC, EC, WP, WG). Do not guess: use empty strings for what you cannot read.")
    try:
        m = llm.chat([{"role": "user", "content": prompt, "images": [b64_jpeg(im, 1280)]}], fmt=LABEL_SCHEMA, temperature=0)
        out = json.loads(m.get("content") or "{}")
    except Exception as e:
        log.warning("label read failed: %s", e)
        return {"readable": False, "error": str(e)[:120]}
    from .interpreter import match_chemical
    raw = (out.get("chemical") or "").strip()
    known = match_chemical(raw) if raw else None
    out["chemical_raw"] = raw
    out["chemical"] = known or (raw if out.get("readable") and raw else None)
    out["known"] = bool(known)
    out["readable"] = bool(out.get("readable") and raw)
    return out


# ---------------------------------------------------------------- used by agent.handle
LABEL_RX = re.compile(r"label|லேபிள்|bottle|பாட்டில்|packet|பாக்கெட்|வாங்கின|வாங்கிய|bought|இதை எவ்வளவு|how much.*(this|use)|"
                      r"this (medicine|pesticide|chemical|product)|இந்த மருந்து|இந்த ?மருந்தை|இது எதுக்கு|எதற்கு பயன்|what is this used|how to use this|"
                      r"இதை எப்படி|what (do|to do) with this|மருந்து பாட்டில்|pesticide|insecticide|fungicide", re.I)


def looks_like_label_request(text, st):
    return bool(LABEL_RX.search(text or "")) or st.get("awaiting") == "chemical"


def _photo_path(image_id):
    from sqlmodel import Session
    from ..db import engine
    from ..models.tables import Photo
    with Session(engine) as s:
        p = s.get(Photo, image_id)
        if not p:
            raise ValueError("photo not found")
        return settings.upload_dir / p.path


def save_diagnosis(image_id, d):
    from sqlmodel import Session
    from ..db import engine
    from ..models.tables import Diagnosis
    with Session(engine) as s:
        s.add(Diagnosis(photo_id=image_id, top_labels_json=json.dumps(d.get("retrieval") or d.get("candidates")),
                        verifier_label=d.get("verifier"), confidence=d.get("confidence") or 0, final_label=d.get("final")))
        s.commit()


def diagnose_for_chat(image_id, crop):
    d = diagnose(_photo_path(image_id), crop)
    if not d.get("retake"):
        save_diagnosis(image_id, d)
    return d


# Leaf photos are checked in the background, so the app can ask "how many days old?" while Gemma looks at the photo.
from concurrent.futures import ThreadPoolExecutor
_bg = ThreadPoolExecutor(max_workers=1)
_jobs = {}


def photo_quality(image_id):
    return quality(_photo_path(image_id), "ask")


def start_diagnosis(image_id, crop):
    key = (image_id, crop)
    if key not in _jobs:
        _jobs[key] = _bg.submit(diagnose_for_chat, image_id, crop)
    return _jobs[key]


def diagnosis_result(image_id, crop, timeout=120):
    try:
        return start_diagnosis(image_id, crop).result(timeout=timeout)
    finally:
        _jobs.pop((image_id, crop), None)


def read_label_for_chat(image_id):
    return read_label(_photo_path(image_id))
