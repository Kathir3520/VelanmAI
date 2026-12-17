"""8.7 Scheme matcher — evaluates eligibility_json rules against the farmer's answers.

Supported rules: owner (bool), crops_any (list), districts_any (list), acres_max, acres_min.
Returns eligible True / False / None (needs an answer) and reason keys for 'why you qualify'.
"""


def match(scheme: dict, farmer: dict):
    rules = scheme.get("eligibility_json") or {}
    reasons, missing = [], []
    for key, val in rules.items():
        if key == "owner":
            have = farmer.get("owner")
            if have is None:
                missing.append("owner")
            elif bool(have) != bool(val):
                return {"eligible": False, "reasons": ["owner_required" if val else "tenant_only"], "missing": []}
            else:
                reasons.append("owner_yes" if val else "tenant_ok")
        elif key == "crops_any":
            crops = farmer.get("crops") or []
            if not crops:
                missing.append("crops")
            elif not set(crops) & set(val):
                return {"eligible": False, "reasons": ["crop_not_covered"], "missing": []}
            else:
                reasons.append("crop_covered")
        elif key == "districts_any":
            d = farmer.get("district")
            if not d:
                missing.append("district")
            elif d not in val:
                return {"eligible": False, "reasons": ["district_not_covered"], "missing": []}
            else:
                reasons.append("district_covered")
        elif key in ("acres_max", "acres_min"):
            a = farmer.get("acres")
            if a is None:
                missing.append("acres")
            elif (key == "acres_max" and a > val) or (key == "acres_min" and a < val):
                return {"eligible": False, "reasons": [key + "_fail"], "missing": []}
            else:
                reasons.append(key + "_ok")
    if missing:
        return {"eligible": None, "reasons": reasons, "missing": missing}
    if not rules:
        reasons.append("all_farmers")
    return {"eligible": True, "reasons": reasons, "missing": []}
