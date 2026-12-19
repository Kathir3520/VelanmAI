"""Import the official CIB&RC "Major Uses of Pesticides" tables (Directorate of PPQS, Govt of India) into
data/pesticides/cib_major_uses.csv — the only source of pesticide doses outside the hand-checked rice file.

    .venv/bin/python -m backend.scripts.import_cib            # download (once) + parse + check + write CSV + report
Files (as on 30.09.2026, from https://ppqs.gov.in/divisions/cib-rc/major-uses-of-pesticides):
    insecticides, fungicides, bio-insecticides, bio-fungicides (single products, agricultural use only).
Every row is checked before it can be used for a dose:
  - the product's strength (e.g. 18.5 % in "Chlorantraniliprole 18.50 % SC") must explain the table:
    a.i. dose ≈ formulation dose × strength / 100 (within 20 %, for the low and the high end of a range);
  - water per hectare must be a number (or range) for a per-tank amount; otherwise the row is kept as "text only"
    (seed treatment, broadcast granules, % solutions, per tree …) and shown exactly as printed, never calculated;
  - rows that fail stay in the CSV with check=rejected:<reason> and are never used.
Combination products, public health and household uses are skipped.
"""
import csv, json, re, sys
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "pesticides"
RAW = OUT / "raw"
CSV_OUT = OUT / "cib_major_uses.csv"
REPORT = OUT / "import_report.json"
BASE = "https://ppqs.gov.in/sites/default/files/"
PAGE = "https://ppqs.gov.in/divisions/cib-rc/major-uses-of-pesticides"
AS_ON = "30.09.2026"
FILES = {   # kind → (official file name, local name)
    "insecticide": ("MUP%20%28insecticide%29%20%2030.09.2026.pdf", "mup_insecticide_2026.pdf"),
    "fungicide": ("Fungicide%20MUP%20%20as%20on%2030.09.2026.pdf", "mup_fungicide_2026.pdf"),
    "bio_insecticide": ("MUP%20%28bio%20insecticide%29%2030.09.2026.pdf", "mup_bioinsecticide_2026.pdf"),
    "bio_fungicide": ("3.%20bio%20fungicides%20MUP%20as%20on%2030.09.2026.pdf", "mup_biofungicide_2026.pdf"),
}
ML_FORMS = {"EC", "SC", "SL", "EW", "OD", "SE", "CS", "ZC", "ME", "FS", "AS", "LF", "EO", "DC", "SS", "L", "LIQUID", "OL", "UL", "ULV"}
G_FORMS = {"WP", "WG", "WDG", "SP", "GR", "CG", "DP", "DS", "WS", "G", "DT", "SG", "GB", "TB", "SPT", "DF", "WSG", "TAB"}
STOP_SECTIONS = re.compile(r"combination|public health|household|locust|for public|for house", re.I)
FORM_RX = re.compile(r"\b(" + "|".join(sorted(ML_FORMS | G_FORMS, key=len, reverse=True)) + r")\b", re.I)
NUM = r"\d+(?:\.\d+)?"
RANGE = re.compile(rf"^\s*({NUM})\s*(?:[-–—]|to)\s*({NUM})\s*$|^\s*({NUM})\s*$")
HEAD = re.compile(r"^(crop|name of crop|agricultural use|common name|dosage|dose|a\.\s*i|formulation|\d\.\s)", re.I)


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    for kind, (remote, local) in FILES.items():
        dst = RAW / local
        if dst.exists() and dst.stat().st_size > 10000:
            continue
        print("downloading", kind)
        r = httpx.get(BASE + remote, timeout=300, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        if not r.content.startswith(b"%PDF"):
            sys.exit(f"{kind}: not a PDF — check {PAGE}")
        dst.write_bytes(r.content)


def clean(c):
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def num_range(cell, water=False):
    """'100–125' → (100, 125); '30' / '125gm' / '1050to 1400 g' → numbers; water: '500Ltr./ha', 'Use 500 Liters spray volume'
    → 500 (the first number before litre words; a drone volume after it is ignored); '' / '-' / % / per-litre text → None."""
    c = clean(cell).replace(",", "")
    c = re.sub(r"(?<=\d)\s*to\s*(?=\d)", " - ", c, flags=re.I)
    if "%" in c or re.search(r"/\s*(l|lit|ltr|litre|liter|100)", c, re.I) or re.search(r"tree|plant|kg seed|sucker|seed", c, re.I):
        return None     # concentrations and per-tree / per-seed doses: shown as printed, never calculated
    if water:
        m = re.match(rf"^\D*?({NUM})(?:\s*[-–—]\s*({NUM}))?", c)
        if m and (re.fullmatch(rf"{NUM}(\s*[-–—]\s*{NUM})?", c.strip()) or re.search(r"lit|ltr|liter|litre|l/ha|spray volume|\(via drone", c, re.I)):
            return float(m.group(1)), float(m.group(2) or m.group(1))
        return None
    c = re.sub(r"\s*(gm|g|ml|gram|grams)\.?\s*$", "", c, flags=re.I)
    m = RANGE.match(c)
    if not m:
        return None
    if m.group(3):
        v = float(m.group(3)); return v, v
    return float(m.group(1)), float(m.group(2))


def unsquash(n):
    """'Tricyclazole75%WP' (spaces lost in the PDF) → 'Tricyclazole 75% WP'."""
    return re.sub(r"%(?=[A-Za-z])", "% ", re.sub(r"(?<=[a-z])(?=\d)", " ", n))


def product_info(name):
    """'Chlorantraniliprole 18.50 % SC' → ('Chlorantraniliprole', 18.5, 'SC')."""
    n = clean(name)
    m = re.search(rf"({NUM})\s*%", n)
    strength = float(m.group(1)) if m else None
    f = FORM_RX.findall(n.upper())
    form = f[-1].upper() if f else ""
    chem = re.split(rf"\s{NUM}\s*%|\s\d", n)[0].strip(" ,(")
    chem = re.sub(r"\s*\([^)]*$", "", chem).strip(" ,")      # a bracket cut off by the strength
    return chem, strength, form


def is_product_row(cells):
    first = clean(cells[0]) if cells else ""
    rest = [clean(c) for c in cells[1:] if clean(c)]
    return bool(first) and not rest and bool(re.search(r"[A-Za-z]{4,}", first)) and (re.search(r"%|\b(EC|SC|WP|WG|SP|GR|SL|CS|DS|FS|AS|EW|OD|SE|DP|CG|WDG)\b", first, re.I) is not None)


def parse(kind, path):
    import pdfplumber
    rows, product, crop, stop = [], None, "", False
    with pdfplumber.open(path) as pdf:
        for pn, page in enumerate(pdf.pages, 1):
            if pn == 1:
                continue
            text = page.extract_text() or ""
            head = "\n".join(text.splitlines()[:4])
            if STOP_SECTIONS.search(head) and pn > 2:
                stop = True
            if stop:
                break
            for t in page.extract_tables():
                for raw in t:
                    cells = [c for c in raw]
                    if not any(clean(c) for c in cells):
                        continue
                    if is_product_row(cells):
                        product = unsquash(clean(cells[0])); crop = ""
                        if "+" in product:
                            product = None   # combination product: skipped
                        continue
                    if not product or HEAD.match(clean(cells[0])) or HEAD.match(clean(cells[1]) if len(cells) > 1 else ""):
                        continue
                    # by position: cell 0 = crop (empty / None = same crop as the row above), then the first text cell = pest,
                    # then the non-empty cells = a.i., formulation, water, waiting days (None cells are merged columns)
                    c0 = clean(cells[0])
                    crop = c0 or crop
                    rest = [clean(c) for c in cells[1:] if c is not None and clean(c) != ""]
                    pest = rest[0] if rest and re.search(r"[A-Za-z]{3,}", rest[0]) else ""
                    nums = rest[1:] if pest else rest
                    rows.append({"kind": kind, "page": pn, "product": product, "crop_raw": crop, "pest": pest, "cells": nums})
    return rows


def check(r):
    chem, strength, form = product_info(r["product"])
    r.update(chemical=chem, strength_pct=strength, formulation=form)
    unit = "ml" if form in ML_FORMS else "g" if form in G_FORMS else ""
    r["form_unit"] = unit
    cells = r.pop("cells")
    if len(cells) < 3:
        r["check"] = "rejected:too_few_columns"; return r
    *dose_cells, wait = cells
    r["waiting_days"] = int(float(wait)) if re.fullmatch(r"\d+(\.\d+)?", wait) else None
    r["waiting_text"] = wait
    if len(dose_cells) == 2:          # a.i. missing ('-') in some bio rows
        ai_c, form_c, water_c = "", dose_cells[0], dose_cells[1]
    elif len(dose_cells) == 3:
        ai_c, form_c, water_c = dose_cells
    else:
        r["check"] = f"rejected:{len(dose_cells)}_dose_columns"; return r
    r["dose_text"] = f"a.i. {ai_c or '-'} · formulation {form_c} · water {water_c} L/ha"
    ai, fm, wa = num_range(ai_c), num_range(form_c), num_range(water_c, water=True)
    if r["waiting_days"] is None:   # "… 14 days before the harvest" → 14 (text kept as printed too)
        m = re.search(r"(\d+)\s*days?", wait, re.I)
        r["waiting_days"] = int(m.group(1)) if m else None
    kg = re.fullmatch(rf"({NUM})(?:\s*[-–]\s*({NUM}))?\s*kg", form_c.replace(" ", ""), re.I)
    if kg and not fm:
        fm = (float(kg.group(1)) * 1000, float(kg.group(2) or kg.group(1)) * 1000); unit = r["form_unit"] = "g"
    if not fm:
        r["check"] = "text_only"; return r                   # %, per litre, per tree, seed treatment …: shown as printed
    r.update(form_min=fm[0], form_max=fm[1], ai_min=ai[0] if ai else None, ai_max=ai[1] if ai else None,
             water_min=wa[0] if wa else None, water_max=wa[1] if wa else None)
    if ai and strength and unit:
        for a_, f_ in ((ai[0], fm[0]), (ai[1], fm[1])):
            expect = f_ * strength / 100
            if not expect or abs(a_ - expect) / expect > 0.20:
                r["check"] = f"rejected:ai_mismatch({a_} vs {f_}x{strength}%)"; return r
        r["check"] = "ok" if wa else "ok_no_water"
    elif not unit:
        r["check"] = "rejected:unknown_formulation_unit"
    else:
        r["check"] = "ok_unchecked" if wa else "text_only"   # bio products: no a.i. column to cross-check
    return r


COLS = ["kind", "chemical", "strength_pct", "formulation", "product", "crop_raw", "pest", "ai_min", "ai_max", "form_min", "form_max", "form_unit",
        "water_min", "water_max", "waiting_days", "waiting_text", "dose_text", "check", "page", "source"]


def main():
    download()
    OUT.mkdir(parents=True, exist_ok=True)
    out, report = [], {"as_on": AS_ON, "source": PAGE, "files": {}}
    for kind, (_, local) in FILES.items():
        rows = [check(r) for r in parse(kind, RAW / local)]
        for r in rows:
            r["source"] = f"CIB&RC Major Uses of Pesticides ({kind.replace('_', '-')}) as on {AS_ON}, page {r['page']}"
        counts = {}
        for r in rows:
            k = r["check"].split(":")[0] if r["check"].startswith("rejected") else r["check"]
            counts[k] = counts.get(k, 0) + 1
        report["files"][kind] = {"rows": len(rows), "products": len({r["product"] for r in rows}), **counts}
        print(f"{kind:16} rows {len(rows):4}  products {report['files'][kind]['products']:3}  {counts}")
        out += rows
    with open(CSV_OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore"); w.writeheader(); w.writerows(out)
    REPORT.write_text(json.dumps(report, indent=1))
    print(f"wrote {CSV_OUT} ({len(out)} rows)")


if __name__ == "__main__":
    main()
