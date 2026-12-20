"""Keyword search (BM25) over knowledge/*.md, contingency/*.md and data rows (pests, calendar, schemes).
Results carry Tamil + English text and the source_url."""
import json, re
from functools import lru_cache
from rank_bm25 import BM25Okapi
from ..config import settings
from .. import refdata
from ..texts import T

INDEX = settings.data_dir / "indexes" / "search.json"
STOP = set("the a an of in to for and or is are be it on with what how when which my i do does should can at by from this that".split())


def tokens(text: str):
    out = []
    for w in re.findall(r"[\w஀-௿]+", (text or "").lower()):
        if w in STOP:
            continue
        out.append(w)
        if re.search(r"[஀-௿]", w) and len(w) > 4:
            out.append(w[:4])  # Tamil words carry suffixes; a prefix token helps matching
        elif len(w) > 5:
            out.append(w[:5])
    return out


def _front_matter(txt):
    meta = {}
    if txt.startswith("---"):
        _, fm, body = txt.split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        return meta, body
    return meta, txt


def build_docs():
    docs = []
    for folder in ("knowledge", "contingency"):
        for p in sorted((settings.data_dir / folder).glob("*.md")):
            meta, body = _front_matter(p.read_text(encoding="utf-8"))
            src = re.search(r"^Source:\s*(\S+)(?:.*verified:\s*(\w+))?", body, re.M)   # data pack style "Source: URL (verified: no)"
            if src and not meta.get("source_url"):
                meta["source_url"] = src.group(1)
                meta["verified"] = (src.group(2) or "no").lower()
            if not meta.get("title"):
                h = re.search(r"^#\s+(.+)$", body, re.M)
                if h:
                    meta["title"] = h.group(1).strip()
            mixed = "lang" not in meta   # data pack files hold English and Tamil together
            paras, cur = [], ""
            for para in re.split(r"\n\s*\n", body):
                cur = (cur + "\n" + para).strip()
                if len(cur.split()) > 120:
                    paras.append(cur); cur = ""
            if cur:
                paras.append(cur)
            for i, chunk in enumerate(paras):
                lang = meta.get("lang", "en")
                docs.append({"id": f"{p.stem}#{i}", "title": meta.get("title", p.stem), "text_en": chunk if (lang == "en" or mixed) else "",
                             "text_ta": chunk if (lang == "ta" or mixed) else "", "source_url": meta.get("source_url"), "kind": folder,
                             "verified": meta.get("verified", "no") == "yes", "sample": False})
    for r in refdata.rows("pests"):
        if r["type"] == "healthy":
            continue
        en = (f"{r['name_en']} in {r['crop_id']}. Also called: {', '.join(r.get('local_names') or [])}. Symptoms: {r.get('symptoms_en')}. "
              f"Spray only when: {r.get('threshold_text')}. Non-chemical / bio options: {r.get('ipm_bio_options')}. Seen from day "
              f"{r.get('stage_days_from')} to {r.get('stage_days_to')} after sowing.")
        ta = T("bot.index.pest", "ta", name=r["name_ta"], symptoms=r.get("symptoms_ta"), threshold=r.get("threshold_text_ta"), ipm=r.get("ipm_bio_options_ta"))
        docs.append({"id": f"pest:{r['pest_id']}", "title": r["name_en"], "text_en": en, "text_ta": ta, "source_url": r.get("source_url"),
                     "kind": "pest", "pest_id": r["pest_id"], "crop": r["crop_id"], "verified": bool(r["_verified"]), "sample": bool(r["_sample"])})
    by_stage = {}
    for r in refdata.rows("crop_calendar"):
        by_stage.setdefault((r["crop_id"], r["method"], r.get("stage")), []).append(r)
    for (crop, method, stage), rows in by_stage.items():
        cr = refdata.one("crops", crop_id=crop) or {}
        en = f"{crop} ({method}; for {cr.get('variety', '')}, {cr.get('duration_days', '')} days — short duration, not samba) {stage} stage tasks, days after sowing: " + "; ".join(f"day {r['due_from_day']}-{r['due_until_day']}: {r['task_en']}" for r in rows)
        ta = "; ".join(T("bot.index.calDay", "ta", **{"from": r["due_from_day"]}, until=r["due_until_day"], task=r["task_ta"]) for r in rows)
        docs.append({"id": f"cal:{crop}:{method}:{stage}", "title": f"{crop} {stage}", "text_en": en, "text_ta": ta, "kind": "calendar",
                     "source_url": rows[0].get("source_url"), "crop": crop, "verified": all(r["_verified"] for r in rows), "sample": bool(rows[0]["_sample"])})
    for r in refdata.rows("schemes"):
        en = f"Scheme {r['name_en']} ({r['category']}): {r.get('benefit_en')}. Who: {r.get('who_en')}. Documents: {r.get('documents')}. Apply at: {r.get('where_to_apply')}."
        ta = T("bot.index.scheme", "ta", name=r["name_ta"], benefit=r.get("benefit_ta"), who=r.get("who_ta"), documents=r.get("documents_ta"), where=r.get("where_to_apply_ta"))
        docs.append({"id": f"scheme:{r['scheme_id']}", "title": r["name_en"], "text_en": en, "text_ta": ta, "kind": "scheme",
                     "source_url": r.get("official_url"), "verified": bool(r["_verified"]), "sample": bool(r["_sample"])})
    seen = set()
    for r in refdata.rows("crops"):
        if r["crop_id"] in seen:
            continue
        seen.add(r["crop_id"])
        v = dict(name=r["name_en"], name_ta=r["name_ta"], variety=r.get("variety"), days=r.get("duration_days"), months=r.get("sowing_months"),
                 soil=r.get("soil_pref"), water=r.get("water_need"), organic=r.get("organic_inputs"))
        en = T("bot.index.crop", "en", **v) + (f" Note: {r['notes']}" if r.get("notes") else "")
        docs.append({"id": f"crop:{r['crop_id']}", "title": r["name_en"], "text_en": en, "text_ta": T("bot.index.crop", "ta", **v), "kind": "crop",
                     "crop": r["crop_id"], "source_url": r.get("source_url"), "verified": bool(r["_verified"]), "sample": bool(r["_sample"]),
                     "aliases": " ".join(r.get("aliases") or []) if isinstance(r.get("aliases"), list) else (r.get("aliases") or "")})
    pests = {p["pest_id"]: p for p in refdata.rows("pests")}
    crops = {c["crop_id"]: c for c in refdata.rows("crops")}
    for r in refdata.rows("pesticide_use"):  # no dose numbers here: doses only come from the dose engine after a read-back
        p, c = pests.get(r["pest_id"], {}), crops.get(r["crop_id"], {})
        mix = r.get("combination_allowed") in (True, "yes")
        en = T("bot.index.pesticide", "en", chemical=r["chemical"], type=r.get("type"), pest=p.get("name_en", r["pest_id"]), crop=c.get("name_en", r["crop_id"]),
               wait=r.get("waiting_days") if r.get("waiting_days") not in (None, "") else "not stated", mix=T("bot.ask.mixYes" if mix else "bot.ask.mixNo", "en"))
        ta = T("bot.index.pesticide", "ta", chemical=r.get("chemical_ta") or r["chemical"], type=r.get("type"), pest=p.get("name_ta", r["pest_id"]),
               crop=c.get("name_ta", r["crop_id"]), wait=r.get("waiting_days") if r.get("waiting_days") not in (None, "") else "—",
               mix=T("bot.ask.mixYes" if mix else "bot.ask.mixNo", "ta"))
        docs.append({"id": f"use:{r['pest_id']}:{r['chemical']}", "title": f"{r['chemical']} — {p.get('name_en', r['pest_id'])}", "text_en": en, "text_ta": ta,
                     "kind": "pesticide", "pest_id": r["pest_id"], "crop": r["crop_id"], "chemical": r["chemical"],
                     "source_url": r.get("source_url"), "verified": bool(r["_verified"]), "sample": bool(r["_sample"])})
    docs += disease_docs() + condition_docs()
    return docs


def condition_docs():
    """Round 4: water shortage, waterlogging, nutrient shortages, old leaves, insect chewing (data/disease/conditions.json)."""
    try:
        from . import disease
        cs = disease._conditions()
    except Exception:
        return []
    out = []
    for cid in (cs.get("conditions") or {}):
        c = disease.condition(cid)
        en = f"{c['name_en']} — not a disease. Signs: {c['signs']} How to check: {c['check']} What to do: {c['care']}"
        out.append({"id": f"condition:{cid}", "title": c["name_en"], "text_en": en, "text_ta": "", "kind": "knowledge",
                    "source_url": c["source"].get("url"), "verified": False, "sample": False,
                    "aliases": c["name_ta"]})
    return out


def disease_docs():
    """Round 4: tomato, potato, maize, chilli, banana, cotton diseases (data/disease/knowledge.json), so typed questions use the same facts."""
    try:
        from . import disease
        kb = disease._knowledge_file()
    except Exception:
        return []
    out = []
    for lab, d in (kb.get("diseases") or {}).items():
        if d.get("rice_from_pests") or d.get("healthy"):
            continue   # rice pests are indexed above; healthy entries have no text
        k = disease.knowledge(lab)
        if not k:
            continue
        sim = "; ".join(f"vs {disease.labels().get(o, {}).get('name_en', o)}: {t}" for o, t in (k.get("similar") or {}).items())
        en = " ".join(x for x in (f"{k['name_en']} of {k['crop']} ({k.get('pathogen')}).", f"Symptoms: {k.get('symptoms')}", f"Favourable conditions: {k.get('conditions')}",
                                  f"Similar problems: {sim}." if sim else "", f"Non-chemical care: {k.get('cultural')}", f"Chemicals named by the source (no dose here; confirm with the officer): {k.get('chemicals')}",
                                  k.get("note") or "") if x)
        out.append({"id": f"disease:{lab}", "title": k["name_en"], "text_en": en, "text_ta": "", "kind": "knowledge", "crop": k["crop"],
                    "source_url": (k.get("source") or {}).get("url"), "verified": False, "sample": False, "aliases": k["name_ta"]})
    return out


def save_index():
    docs = build_docs()
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(docs, ensure_ascii=False))
    _index.cache_clear()
    return len(docs)


@lru_cache(maxsize=1)
def _index():
    docs = json.loads(INDEX.read_text()) if INDEX.exists() else build_docs()
    corpus = [tokens(f"{d['title']} {d['text_en']} {d['text_ta']} {d.get('pest_id', '')} {d.get('aliases', '')}") for d in docs]
    return docs, BM25Okapi(corpus)


def search(query: str, k=4, pest_id=None, crop=None):
    docs, bm = _index()
    scores = bm.get_scores(tokens(query))
    ranked = []
    for d, s in zip(docs, scores):
        if pest_id and d.get("pest_id") == pest_id:
            s += 5
        if crop and d.get("crop") and d["crop"] != crop:
            s = s - 2 if crop.startswith(d["crop"]) or d["crop"].startswith(crop) else s * 0.4   # paddy vs paddy_samba stay close
        if s > 0:
            ranked.append((s, d))
    ranked.sort(key=lambda x: -x[0])
    return [{**d, "score": round(float(s), 2)} for s, d in ranked[:k]]
