"""Fix local words in transcripts using glossary.csv (rapidfuzz, threshold 85)."""
import re
from rapidfuzz import fuzz, process
from .. import refdata

THRESHOLD = 85


def _terms():
    out = {}
    for r in refdata.rows("glossary"):
        for v in r.get("variants") or []:      # Tanglish spellings typed by farmers
            if len(v) > 3:
                out.setdefault(v.lower(), r)
        if r.get("local_term"):
            out[r["local_term"]] = r
    return out


def correct(text: str):
    """Returns (corrected_text, [(heard, meant)]). Multi-word terms first, then single words."""
    terms = _terms()
    if not terms:
        return text, []
    fixes = []
    out = text
    for term in sorted((t for t in terms if " " in t), key=len, reverse=True):
        if term in out and terms[term]["standard_ta"] != term:
            out = out.replace(term, terms[term]["standard_ta"]); fixes.append((term, terms[term]["standard_ta"]))
    single = [t for t in terms if " " not in t]
    std_words = {w for r in terms.values() for w in (r.get("standard_ta") or "").split()}  # already standard: leave alone
    words = out.split()
    for i, w in enumerate(words):
        core = w.strip(".,?!")
        if core in std_words:
            continue
        latin = not re.search(r"[\u0B80-\u0BFF]", core)
        if len(core) < 3 or core in single or latin:
            # English letters: exact Tanglish variants only (fuzzy matching turned "are" into "acre")
            m = (core, 100, None) if core in single else None
        else:
            m = process.extractOne(core, single, scorer=fuzz.ratio, score_cutoff=THRESHOLD)
        if m:
            std = terms[m[0]]["standard_ta"]
            if std != core and m[0] != std:
                words[i] = w.replace(core, std); fixes.append((core, std))
    return " ".join(words), fixes


def relevant(text: str, limit=12):
    terms = _terms()
    hits = []
    for t, r in terms.items():
        if t in text or (len(t) > 3 and fuzz.partial_ratio(t, text) >= THRESHOLD):
            hits.append(r)
    return hits[:limit]
