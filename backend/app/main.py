from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .config import settings
from . import db

@asynccontextmanager
async def lifespan(app):
    db.init_db()
    from .services import scheduler
    scheduler.start()
    if settings.warmup_on_start:
        from . import warmup
        warmup.start()
    yield
    scheduler.stop()

app = FastAPI(title="Tamil Farming Assistant", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin, "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
app.mount("/audio", StaticFiles(directory=settings.audio_dir), name="audio")
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")
_ref = settings.audio_dir.parent / "paddy_doctor"
_ref.mkdir(exist_ok=True)
app.mount("/refphotos", StaticFiles(directory=_ref), name="refphotos")  # verified Paddy Doctor reference photos
_dref = settings.data_dir / "disease" / "refs"
_dref.mkdir(parents=True, exist_ok=True)
app.mount("/diseaserefs", StaticFiles(directory=_dref), name="diseaserefs")  # Round 4: PlantDoc / banana / cotton reference photos

@app.get("/health")
def health():
    from . import warmup
    st = warmup.STATE
    ready = st["ready"] or not settings.warmup_on_start
    return {"ok": True, "ready": ready, "warmed": st["done"], "warmup_seconds": st["seconds"]}

from .routers import ROUTERS  # noqa: E402
for r in ROUTERS:
    app.include_router(r)
