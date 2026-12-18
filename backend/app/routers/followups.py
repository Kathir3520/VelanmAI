from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from ..services import followups as svc

router = APIRouter(prefix="/followups", tags=["followups"])


@router.get("/due")
def due():
    return {"followups": svc.due()}


class ReplyIn(BaseModel):
    outcome: Literal["better", "same", "worse"]
    lang: str = Field(default="ta", pattern="^(ta|en)$")


@router.post("/{fid}/reply")
def reply(fid: int, body: ReplyIn):
    r = svc.reply(fid, body.outcome, body.lang)
    if not r:
        raise HTTPException(404, "follow-up not found")
    return r


@router.post("/{fid}/dismiss")
def dismiss(fid: int):
    if not svc.dismiss(fid):
        raise HTTPException(404, "follow-up not found")
    return {"ok": True}
