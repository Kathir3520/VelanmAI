from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from ..db import get_session
from ..models.tables import Profile, FarmCrop
from ..services import farm as farm_svc

router = APIRouter(tags=["profile"])


class ProfileIn(BaseModel):
    language: Optional[str] = Field(default=None, pattern="^(ta|en)$")
    district: Optional[str] = Field(default=None, max_length=60)
    village: Optional[str] = Field(default=None, max_length=80)


@router.post("/profile")
def save_profile(body: ProfileIn, s: Session = Depends(get_session)):
    p = s.get(Profile, 1) or Profile(id=1)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    s.add(p); s.commit(); s.refresh(p)
    return p


@router.get("/profile")
def get_profile(s: Session = Depends(get_session)):
    p = s.get(Profile, 1)
    if not p:
        return {"profile": None, "crops": []}
    crops = s.exec(select(FarmCrop).order_by(FarmCrop.id)).all()
    return {"profile": p, "crops": [farm_svc.crop_summary(s, c, p) for c in crops]}
