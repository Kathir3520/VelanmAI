from fastapi import APIRouter
from .. import refdata
from ..refschema import DATASETS

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/status")
def status():
    out = {}
    for name in DATASETS:
        rs = refdata.rows(name)
        out[name] = {"rows": len(rs), "sample": refdata.is_sample(name), "unverified": sum(1 for r in rs if not r["_verified"])}
    cr = refdata.claim_rules()
    out["claim_rules"] = {"rows": len(cr.get("tasks", {})), "sample": cr.get("_sample", True), "unverified": 0 if cr.get("verified") else 1}
    return out
