import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import require_any
from app.api.routes import (
    analytics,
    appointments,
    auth,
    campaigns,
    consultation_requests,
    content,
    conversations,
    faqs,
    feedback,
    patient_imports,
    patients,
    staff,
    templates,
    webhooks,
)
from app.api.routes.content import media_response
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.logging import configure_logging
from app.core.seed import seed_database
from app.models.admin_user import AdminUser
from app.services.content.storage import LocalMediaStorage, StorageError, get_storage
from app.workers.campaign_worker import campaign_worker_loop
from app.workers.feedback_worker import feedback_worker_loop
from app.workers.reminder_worker import reminder_worker_loop

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    settings.validate_runtime()
    _check_media_storage()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    stop = asyncio.Event()
    workers: list[asyncio.Task] = []
    if settings.campaign_worker_enabled:
        workers.append(asyncio.create_task(campaign_worker_loop(stop)))
        workers.append(asyncio.create_task(reminder_worker_loop(stop)))
        workers.append(asyncio.create_task(feedback_worker_loop(stop)))
    yield
    stop.set()
    if workers:
        await asyncio.gather(*workers, return_exceptions=True)


def _check_media_storage() -> None:
    """Uploads must survive redeploys; on Railway that requires a volume mounted at this path."""
    try:
        storage = get_storage()
    except (StorageError, OSError) as exc:
        logger.error("Media storage is unavailable: %s", exc)
        return
    if not isinstance(storage, LocalMediaStorage):
        return
    try:
        storage.check_writable()
    except StorageError as exc:
        logger.error("%s Uploads will fail until this is fixed.", exc)
        return
    logger.info("Media storage ready at %s (%d files).", storage.root.resolve(), storage.file_count())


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
    app.include_router(staff.router, prefix="/api/staff", tags=["staff"])
    app.include_router(patients.router, prefix="/api/patients", tags=["patients"])
    app.include_router(patient_imports.router, prefix="/api/patient-imports", tags=["patient-imports"])
    app.include_router(appointments.router, prefix="/api/appointments", tags=["appointments"])
    app.include_router(
        consultation_requests.router,
        prefix="/api/consultation-requests",
        tags=["consultation-requests"],
    )
    app.include_router(content.router, prefix="/api/content", tags=["content"])
    app.include_router(campaigns.router, prefix="/api/campaigns", tags=["campaigns"])
    app.include_router(templates.router, prefix="/api/templates", tags=["templates"])
    app.include_router(conversations.router, prefix="/api/conversations", tags=["conversations"])
    app.include_router(faqs.router, prefix="/api/faqs", tags=["faqs"])
    app.include_router(feedback.router, prefix="/api/feedback", tags=["feedback"])
    app.include_router(feedback.public_router, prefix="/feedback", tags=["feedback"])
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
    def segments(
        _: AdminUser = Depends(
            require_any("patients.view", "patients.create", "campaigns.view", "campaigns.create")
        ),
    ) -> list[dict]:
        return [
            {"slug": "rhinoplasty_interested", "name": "Rhinoplasty interested"},
            {"slug": "general_ent", "name": "General ENT"},
            {"slug": "clinic_updates", "name": "Clinic updates"},
            {"slug": "all_opted_in", "name": "All opted-in patients"},
        ]

    return app


app = create_app()
