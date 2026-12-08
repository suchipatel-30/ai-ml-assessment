import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text

from app.config import settings
from app.database import SessionLocal, engine, init_db
from app.models import User
from app.routers import admin, auth, catalog, chat, search
from app.security import hash_password
from app.services import calibration, storage
from app.services.embedding import embedder
from app.services.semantic import semantic

log = logging.getLogger("app")
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def seed_admin() -> None:
    with SessionLocal() as db:
        if not db.scalar(select(User.id).where(User.role == "admin")):
            db.add(User(email=settings.admin_email.lower(), full_name=settings.admin_name,
                        password_hash=hash_password(settings.admin_password), role="admin", onboarding_completed=True))
            db.commit()
            log.warning("Seeded admin user %s", settings.admin_email)


@asynccontextmanager
async def lifespan(_: FastAPI):
    storage.ensure_dirs()
    init_db()
    seed_admin()
    if settings.preload_model:  # load SigLIP 2 in the background so the server starts accepting requests immediately
        def _preload():  # one thread, one model after the other: importing transformers from two threads at once breaks
            embedder.load()
            semantic.load()
            try:
                calibration.warmup()
            except Exception:  # empty database etc. - calibrated lazily on first search
                log.exception("calibration warm-up skipped")

        threading.Thread(target=_preload, daemon=True).start()
    yield


app = FastAPI(title="Visual Product Search & Recommendation", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"], allow_headers=["*"])

app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/health", tags=["meta"])
def health():
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok", "model_loaded": embedder.loaded, "model": settings.embed_model, "device": embedder.device}


app.mount("/media", StaticFiles(directory=str(storage.ROOT), check_dir=False), name="media")
app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
