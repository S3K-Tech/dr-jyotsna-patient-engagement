import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes import analytics, auth, campaigns, content, conversations, faqs, patients, templates, webhooks
from app.api.routes.content import media_response
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.logging import configure_logging
from app.core.seed import seed_database
from app.models.admin_user import AdminUser
from app.workers.campaign_worker import campaign_worker_loop

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    settings.validate_runtime()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    stop = asyncio.Event()
    worker = None
    if settings.campaign_worker_enabled:
        worker = asyncio.create_task(campaign_worker_loop(stop))
    yield
    stop.set()
    if worker is not None:
        await worker


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Dr. Jyotsna Jagtap Patient Engagement",
        summary="WhatsApp patient engagement for the ENT Hospital & Rhinoplasty Center.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
    app.include_router(patients.router, prefix="/api/patients", tags=["patients"])
    app.include_router(content.router, prefix="/api/content", tags=["content"])
    app.include_router(campaigns.router, prefix="/api/campaigns", tags=["campaigns"])
    app.include_router(templates.router, prefix="/api/templates", tags=["templates"])
    app.include_router(conversations.router, prefix="/api/conversations", tags=["conversations"])
    app.include_router(faqs.router, prefix="/api/faqs", tags=["faqs"])
    app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])
    app.include_router(webhooks.router, prefix="/api/webhooks", tags=["webhooks"])

    @app.get("/api/health")
    def health(db: Session = Depends(get_db)) -> dict:
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get("/media/{key}")
    def public_media(key: str):
        return media_response(key)

    @app.get("/api/segments")
    def segments(_: AdminUser = Depends(get_current_user)) -> list[dict]:
        return [
            {"slug": "rhinoplasty_interested", "name": "Rhinoplasty interested"},
            {"slug": "general_ent", "name": "General ENT"},
            {"slug": "clinic_updates", "name": "Clinic updates"},
            {"slug": "all_opted_in", "name": "All opted-in patients"},
        ]

    return app


app = create_app()
