"""8.2 Fertiliser calculator — N/P/K need from crops.csv x soil factor x area, converted to bags."""
import math
from .dose import ACRE_TO_HA


def _fert(ferts, name):
    for f in ferts:
        if f["product"].lower() == name.lower():
            return f
    raise KeyError(f"fertiliser '{name}' missing in fertilisers.csv")


def soil_factors(adjust_rows, ratings):
    """ratings: {'N': 'L', 'P': 'M', 'K': 'M'} -> {'N': 1.25, ...}. Missing -> 1.0"""
    out = {}
    for nut in ("N", "P", "K"):
        f = next((r["factor"] for r in adjust_rows if r["nutrient"] == nut and r["rating"] == ratings.get(nut)), None)
        out[nut] = f if f is not None else 1.0
    return out


def nutrient_need(crop, acres, factors):
    ha = acres * ACRE_TO_HA
    return {
        "N": (crop.get("npk_n_kg_per_ha") or 0) * factors["N"] * ha,
        "P2O5": (crop.get("npk_p_kg_per_ha") or 0) * factors["P"] * ha,
        "K2O": (crop.get("npk_k_kg_per_ha") or 0) * factors["K"] * ha,
    }


def products_for(n, p2o5, k2o, ferts):
    """DAP covers P (and gives some N); urea covers the rest of N; MOP covers K."""
    dap_f, urea_f, mop_f = _fert(ferts, "DAP"), _fert(ferts, "Urea"), _fert(ferts, "MOP")
    dap = p2o5 / (dap_f["p2o5_pct"] / 100) if p2o5 > 0 else 0
    n_from_dap = dap * dap_f["n_pct"] / 100
    urea = max(0.0, n - n_from_dap) / (urea_f["n_pct"] / 100)
    mop = k2o / (mop_f["k2o_pct"] / 100) if k2o > 0 else 0
    out = []
    for f, kg in ((dap_f, dap), (urea_f, urea), (mop_f, mop)):
        if kg > 0.05:
            out.append({"product": f["product"], "name_ta": f.get("name_ta") or f["product"], "kg": round(kg, 1),
                        "bags": math.ceil(round(kg / f["bag_kg"], 6)), "bag_kg": f["bag_kg"]})
    return out


def calc_splits(crop, acres, factors, splits, ferts):
    """splits: list of {task_id, n, p, k} percentages. Returns per-task products + season total."""
    need = nutrient_need(crop, acres, factors)
    per_task = {}
    totals = {}
    for sp in splits:
        prods = products_for(need["N"] * sp["n"] / 100, need["P2O5"] * sp["p"] / 100, need["K2O"] * sp["k"] / 100, ferts)
        per_task[sp["task_id"]] = prods
        for pr in prods:
            t = totals.setdefault(pr["product"], {**pr, "kg": 0})
            t["kg"] += pr["kg"]
    for t in totals.values():
        bag = next(f["bag_kg"] for f in ferts if f["product"] == t["product"])
        t["kg"] = round(t["kg"], 1)
        t["bags"] = math.ceil(round(t["kg"] / bag, 6))
    return {"need_kg": {k: round(v, 1) for k, v in need.items()}, "factors": factors, "per_task": per_task, "total": list(totals.values())}


def calc_fertiliser(crop, acres, factors, ferts):
    """Whole-season totals using the spec formula (no splits)."""
    need = nutrient_need(crop, acres, factors)
    return {"need_kg": {k: round(v, 1) for k, v in need.items()}, "products": products_for(need["N"], need["P2O5"], need["K2O"], ferts)}


def fixed_plan(task_rows, acres, ferts, product_of):
    """Calendar gives kg per acre for each fertiliser task (real data pack). product_of(input_id) -> fertilisers.csv product.
    Returns the same shape as calc_splits: per-task products, season totals and the nutrients they supply."""
    per_task, totals = {}, {}
    need = {"N": 0.0, "P2O5": 0.0, "K2O": 0.0}
    for r in task_rows:
        prod = product_of(r.get("input_id"))
        if not prod or not r.get("qty_per_acre"):
            continue
        f = _fert(ferts, prod)
        kg = r["qty_per_acre"] * acres
        item = {"product": f["product"], "name_ta": f.get("name_ta") or f["product"], "kg": round(kg, 1),
                "bags": math.ceil(round(kg / f["bag_kg"], 6)), "bag_kg": f["bag_kg"]}
        per_task.setdefault(r["task_id"], []).append(item)
        t = totals.setdefault(f["product"], {**item, "kg": 0})
        t["kg"] += kg
        need["N"] += kg * f["n_pct"] / 100
        need["P2O5"] += kg * f["p2o5_pct"] / 100
        need["K2O"] += kg * f["k2o_pct"] / 100
    for t in totals.values():
        t["kg"] = round(t["kg"], 1)
        t["bags"] = math.ceil(round(t["kg"] / t["bag_kg"], 6))
    return {"need_kg": {k: round(v, 1) for k, v in need.items()}, "factors": None, "per_task": per_task, "total": list(totals.values())}
