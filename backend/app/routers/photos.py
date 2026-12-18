import json, logging, uuid
from typing import Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlmodel import Session
from starlette.concurrency import run_in_threadpool
from ..config import settings
from ..db import engine
from ..models.tables import Photo
from ..ai import vision

router = APIRouter(prefix="/photos", tags=["photos"])
log = logging.getLogger("photos")
MAX_BYTES = 12 * 1024 * 1024
PURPOSES = {"ask", "label"} | {f"claim_{k}" for k in ("field", "closeup", "corner", "other")}


@router.post("")
async def upload(file: UploadFile = File(...), purpose: str = Form("ask"), lat: Optional[float] = Form(None), lon: Optional[float] = Form(None)):
    if purpose not in PURPOSES:
        raise HTTPException(400, "unknown purpose")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "photo too large")
    name = f"{uuid.uuid4().hex}.jpg"
    path = settings.upload_dir / name
    try:
        im = vision.open_image(__import__("io").BytesIO(data))
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "not a photo")
    im.thumbnail((2048, 2048))  # keep uploads small on disk
    im.save(path, "JPEG", quality=88)
    q = await run_in_threadpool(vision.quality, path, "label" if purpose == "label" else ("ask" if purpose == "ask" else "claim"))
    with Session(engine) as s:
        p = Photo(path=name, lat=lat, lon=lon, quality_ok=q["ok"], quality_json=json.dumps(q), purpose=purpose)
        s.add(p); s.commit(); s.refresh(p)
        return {"id": p.id, "url": f"/api/uploads/{name}", "quality": q,
                "retake_text": None if q["ok"] else vision.retake_text(q["problems"])}


def _path(pid):
    with Session(engine) as s:
        p = s.get(Photo, pid)
        if not p:
            raise HTTPException(404, "photo not found")
        return settings.upload_dir / p.path


@router.post("/{pid}/diagnose")
async def diagnose(pid: int, crop: str = "paddy"):
    d = await run_in_threadpool(vision.diagnose, _path(pid), crop)
    if not d.get("retake"):
        vision.save_diagnosis(pid, d)
    return d


@router.post("/{pid}/read-label")
async def read_label(pid: int):
    return await run_in_threadpool(vision.read_label, _path(pid))


@router.get("/index-status")
def index_status():
    return vision.index_status()
