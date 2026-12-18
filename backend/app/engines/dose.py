"""8.1 Dose calculator — plain code, no AI. Only approved (crop, pest, chemical) rows are allowed."""
import math

ACRE_TO_HA = 0.4047


class DoseError(Exception):
    def __init__(self, code: str, approved: list | None = None):
        super().__init__(code)
        self.code = code
        self.approved = approved or []


def _norm(s):
    return (s or "").strip().lower().replace("-", " ")


def approved_for(rows, crop_id, pest_id):
    """All approved rows for a crop+pest; bio options first."""
    m = [r for r in rows if r["crop_id"] == crop_id and r["pest_id"] == pest_id]
    return sorted(m, key=lambda r: (r["type"] not in ("bio", "bio_release"), r["chemical"]))


def instruction_only(r) -> bool:
    """Egg cards / seed treatment rows: not a tank spray, show the note instead of a per-tank amount."""
    return r.get("type") == "bio_release" or not r.get("dose_form_per_ha") or not r.get("water_l_per_ha")


def find_row(rows, crop_id, pest_id, chemical):
    c = _norm(chemical)
    for r in approved_for(rows, crop_id, pest_id):
        if _norm(r["chemical"]) == c or c in _norm(r["chemical"]) or _norm(r["chemical"]) in c:
            return r
    return None


def calc_dose(rows, crop_id, pest_id, chemical, acres, tank_l):
    if not acres or acres <= 0 or not tank_l or tank_l <= 0:
        raise DoseError("bad_input")
    r = find_row(rows, crop_id, pest_id, chemical)
    if not r:
        raise DoseError("not_approved", approved_for(rows, crop_id, pest_id))
    ha = acres * ACRE_TO_HA
    base = {"crop_id": crop_id, "pest_id": pest_id, "chemical": r["chemical"], "chemical_ta": r.get("chemical_ta") or r["chemical"],
            "formulation": r["formulation"], "type": r["type"], "unit": r["unit"], "acres": acres, "tank_l": tank_l,
            "waiting_days": r.get("waiting_days"), "notes": r.get("notes"),
            "mixing_allowed": r.get("combination_allowed") == "yes", "measuring_cup": True,
            "source_url": r.get("source_url"), "verified": bool(r.get("_verified")), "sample": bool(r.get("_sample"))}
    if instruction_only(r):
        total = round(r["dose_form_per_ha"] * ha, 1) if r.get("dose_form_per_ha") else None
        return {**base, "instruction_only": True, "per_tank": None, "tanks": None, "total_product": total, "total_water_l": None}
    # where the label gives a range, show it and calculate with the minimum (data pack rule)
    dmax, wmax = r.get("dose_form_max_per_ha"), r.get("water_l_max")
    base["dose_range_per_ha"] = [r["dose_form_per_ha"], dmax] if dmax and dmax != r["dose_form_per_ha"] else None
    base["water_range_per_ha"] = [r["water_l_per_ha"], wmax] if wmax and wmax != r["water_l_per_ha"] else None
    per_litre = r["dose_form_per_ha"] / r["water_l_per_ha"]
    per_tank = round(per_litre * tank_l, 1)
    total_water = r["water_l_per_ha"] * ha
    tanks = math.ceil(round(total_water / tank_l, 6))
    total_product = round(r["dose_form_per_ha"] * ha, 1)
    return {**base, "instruction_only": False, "per_tank": per_tank, "tanks": tanks, "total_product": total_product,
            "total_water_l": round(total_water)}
