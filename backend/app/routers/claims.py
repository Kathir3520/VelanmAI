import io, json, logging, uuid
from typing import Literal, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool
from ..config import settings
from ..db import engine
from ..models.tables import Claim, ClaimMessage, Photo
from ..services import claim as svc
from .. import clock
from ..ai import vision, tts

router = APIRouter(prefix="/claims", tags=["claims"])
log = logging.getLogger("claims")


def msg_view(m: ClaimMessage):
    return {"id": m.id, "role": m.role, "text": m.text, "extra": json.loads(m.extra_json),
            "audio": [f"/api/audio/{f}" for f in json.loads(m.audio_paths_json)], "created_at": m.created_at}


def claim_view(cid: int):
    with Session(engine) as s:
        c = s.get(Claim, cid)
        if not c:
            raise HTTPException(404, "claim not found")
        msgs = s.exec(select(ClaimMessage).where(ClaimMessage.claim_id == cid).order_by(ClaimMessage.id)).all()
        ph = svc.photos_of(s, cid)
        return {"id": c.id, "status": c.status, "lang": c.lang, "spoke": c.spoke,
                "messages": [msg_view(m) for m in msgs if not json.loads(m.extra_json).get("help")],
                "photos": {k: {"id": p.id, "url": f"/api/uploads/{p.path}", "quality_ok": p.quality_ok,
                               "quality": json.loads(p.quality_json)} for k, p in ph.items()}}


def speak_msg(mid: int, lang: str):
    """Voice for a reply (used when the farmer spoke)."""
    with Session(engine) as s:
        m = s.get(ClaimMessage, mid)
        files = [f for f in tts.synth_sentences(m.text, lang) if f]
        m.audio_paths_json = json.dumps(files); s.add(m); s.commit()


class StartIn(BaseModel):
    lang: Literal["ta", "en"] = "ta"


@router.post("")
def start(body: StartIn = StartIn()):
    return claim_view(svc.start(body.lang))


@router.get("/latest")
def latest():
    with Session(engine) as s:
        c = s.exec(select(Claim).order_by(Claim.id.desc())).first()
        return {"id": c.id, "status": c.status} if c else {"id": None}


@router.get("/{cid}")
def get(cid: int):
    return claim_view(cid)


class AnswerIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    spoke: bool = False


@router.post("/{cid}/answer")
async def answer(cid: int, body: AnswerIn):
    try:
        mid = await run_in_threadpool(svc.answer, cid, body.text.strip(), body.spoke)
    except KeyError:
        raise HTTPException(404, "claim not found")
    v = claim_view(cid)
    if v["spoke"]:
        await run_in_threadpool(speak_msg, mid, v["lang"])
        v = claim_view(cid)
    return v


@router.post("/{cid}/photos")
async def photo(cid: int, file: UploadFile = File(...), slot: str = Form(...), lat: Optional[float] = Form(None), lon: Optional[float] = Form(None)):
    if slot not in svc.PHOTO_SLOTS:
        raise HTTPException(400, "unknown photo slot")
    with Session(engine) as s:
        if not s.get(Claim, cid):
            raise HTTPException(404, "claim not found")
    data = await file.read()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(413, "photo too large")
    try:
        im = vision.open_image(io.BytesIO(data))
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "not a photo")
    im.thumbnail((2048, 2048))
    name = f"claim{cid}_{slot}_{uuid.uuid4().hex[:8]}.jpg"
    path = settings.upload_dir / name
    im.save(path, "JPEG", quality=88)
    q = await run_in_threadpool(vision.quality, path, "claim")
    dmg = await run_in_threadpool(svc.check_damage, path) if q["ok"] and slot in ("field", "closeup") else {}
    q["damage"] = dmg
    with Session(engine) as s:
        p = Photo(path=name, lat=lat, lon=lon, taken_at=clock.now(), quality_ok=q["ok"], quality_json=json.dumps(q, ensure_ascii=False), purpose=f"claim{cid}_{slot}")
        s.add(p); s.commit(); s.refresh(p)
        return {"id": p.id, "slot": slot, "url": f"/api/uploads/{name}", "quality": q,
                "retake_text": None if q["ok"] else vision.retake_text(q["problems"]),
                "taken_at": p.taken_at, "lat": lat, "lon": lon}


@router.post("/{cid}/report")
def report(cid: int):
    try:
        return svc.report(cid)
    except KeyError:
        raise HTTPException(404, "claim not found")


@router.get("/{cid}/tasks")
def tasks(cid: int):
    try:
        return svc.tasks_view(cid)
    except KeyError:
        raise HTTPException(404, "claim not found")


class DoneIn(BaseModel):
    done: bool = True


@router.post("/{cid}/tasks/{tid}/complete")
def complete(cid: int, tid: int, body: DoneIn = DoneIn()):
    try:
        svc.set_task(cid, tid, body.done)
    except KeyError:
        raise HTTPException(404, "task not found")
    return svc.tasks_view(cid)


class DocketIn(BaseModel):
    docket_no: str = Field(max_length=60)


@router.post("/{cid}/docket")
def docket(cid: int, body: DocketIn):
    with Session(engine) as s:
        c = s.get(Claim, cid)
        if not c:
            raise HTTPException(404, "claim not found")
        c.docket_no = body.docket_no.strip() or None
        s.add(c); s.commit()
    return svc.tasks_view(cid)


class HelpIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    spoke: bool = False


@router.post("/{cid}/help")
async def help_(cid: int, body: HelpIn):
    try:
        r = await run_in_threadpool(svc.help_update, cid, body.text.strip(), body.spoke)
    except KeyError:
        raise HTTPException(404, "claim not found")
    files = await run_in_threadpool(tts.synth_sentences, r["reply"], r["lang"])
    r["audio"] = [f"/api/audio/{f}" for f in files if f]
    r["tasks"] = svc.tasks_view(cid)
    return r
