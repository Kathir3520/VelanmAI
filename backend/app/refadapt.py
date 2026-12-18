"""Fill the fields the engines use from the real data pack's column names (real pack ↔ old sample layout).

Nothing here invents a value: every derived field is copied or joined from another column of the same
data, or from crop_stages.csv / glossary.csv. Original columns are kept as they are.
"""

# Paddy Doctor folder → our pest_id (CHANGES_ROUND2.md R2-0). "normal" is the healthy class.
PADDY_DOCTOR = {"blast": "blast", "brown_spot": "brown_spot", "bacterial_leaf_blight": "blb", "dead_heart": "stem_borer"}
HEALTHY_LABEL = "normal"


import re
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def month_numbers(parts):
    """['Jun-Jul (Kuruvai)', 'Dec-Jan (Navarai)', '9'] -> [6, 7, 12, 1, 9] (ranges inclusive, wrap at December)."""
    out = []
    for p in parts or []:
        p = str(p).strip()
        if p.isdigit():
            out.append(int(p)); continue
        m = re.match(r"\s*([A-Za-z]{3})[a-z]*\s*(?:-\s*([A-Za-z]{3})[a-z]*)?", p)
        if not m or m.group(1).lower() not in MONTHS:
            continue
        a = MONTHS.index(m.group(1).lower()) + 1
        b = MONTHS.index(m.group(2).lower()) + 1 if m.group(2) and m.group(2).lower() in MONTHS else a
        n = a
        while True:
            out.append(n)
            if n == b:
                break
            n = n % 12 + 1
    return list(dict.fromkeys(out))


def _join(*parts):
    return "; ".join(p for p in parts if p) or None


def derive(name: str, row: dict, loaded: dict) -> dict:
    if name == "crops":
        row["support_level"] = row.get("support_level") or "full"
        row["aliases"] = row.get("aliases") or []
        row["sowing_month_nums"] = month_numbers(row.get("sowing_months"))
    elif name == "crop_calendar":
        need = row.get("weather_condition") or ""
        if need not in ("spray", "fertiliser", "irrigation", "harvest", "none", ""):
            # real pack says what weather the task needs; the rules engine works on task types
            row["weather_need"] = need
            inputs = {r["input_id"]: r for r in loaded.get("inputs", [])}
            iid = row.get("input_id") or ""
            if inputs.get(iid, {}).get("kind") == "fertiliser":
                row["weather_condition"] = "fertiliser"
            elif row.get("is_check_task") == "yes":
                row["weather_condition"] = "spray"
            elif row["task_id"] in ("harvest", "dry_grain"):
                row["weather_condition"] = "harvest"
            else:
                row["weather_condition"] = "none"
        if row.get("is_check_task") == "yes" and not row.get("weather_condition"):
            row["weather_condition"] = "spray"
    elif name == "pests":
        if not row.get("threshold_text") and row.get("etl"):
            row["threshold_text"] = row["etl"]
        if not row.get("ipm_bio_options"):
            row["ipm_bio_options"] = _join(row.get("bio_control"), row.get("cultural_control"))
        stages = row.get("stages") or []
        if stages and row.get("stage_days_from") is None:
            st = [s for s in loaded.get("crop_stages", []) if s["crop_id"] == row["crop_id"] and s["stage_id"] in stages]
            if st:
                row["stage_days_from"] = min(s["from_day"] for s in st)
                row["stage_days_to"] = max(s["to_day"] for s in st)
        if not row.get("paddy_doctor_label") and row["crop_id"] == "paddy":
            row["paddy_doctor_label"] = next((k for k, v in PADDY_DOCTOR.items() if v == row["pest_id"]), None)
        if not row.get("threshold_text_ta"):
            # Tamil wording from the same data: the calendar's Tamil check task for this pest (it names the threshold)
            chk = [c for c in loaded.get("crop_calendar", []) if c.get("pest_id") == row["pest_id"] and c.get("is_check_task") == "yes"]
            # only when that Tamil task really carries a number from the threshold (e.g. "10% மேல்")
            if chk and row.get("etl") and not row["etl"].lower().startswith("not stated") and re.search(r"\d", chk[0]["task_ta"] or ""):
                row["threshold_text_ta"] = chk[0]["task_ta"]
        if not row.get("ipm_bio_options_ta"):
            bio = [r for r in loaded.get("pesticide_use", []) if r["pest_id"] == row["pest_id"] and r.get("type") in ("bio", "bio_release")
                   and r.get("chemical_ta")]
            if bio:
                row["ipm_bio_options_ta"] = "; ".join(dict.fromkeys(r["chemical_ta"] for r in bio))
        if row.get("etl", "") and row["etl"].lower().startswith("not stated"):
            row["threshold_not_stated"] = True
        if not row.get("local_names"):
            gl = [g for g in loaded.get("glossary", []) if g.get("category") in ("pest", "disease")
                  and g.get("standard_ta") and (g["standard_ta"].replace(" ", "") == row["name_ta"].replace(" ", "")
                                                or ((g.get("english") or "").lower() and (g.get("english") or "").lower() in row["name_en"].lower()))]
            names = []
            for g in gl:
                names += [g["local_term"]] + (g.get("variants") or [])
            row["local_names"] = sorted(set(n for n in names if n))
    elif name == "glossary":
        row["local_term"] = row.get("local_term") or row.get("local_word")
        row["english"] = row.get("english") or row.get("standard_en")
        row["variants"] = row.get("variants") or []
    elif name == "schemes":
        rules = row.get("eligibility_json")
        if rules is None:
            rules = dict(row.get("eligibility_rules") or {})
            if "owns_land" in rules:
                rules["owner"] = rules.pop("owns_land")
            row["eligibility_json"] = rules
        row["official_url"] = row.get("official_url") or row.get("source_url")
        row["where_to_apply"] = row.get("where_to_apply") or row.get("how_to_apply_en")
    return row
