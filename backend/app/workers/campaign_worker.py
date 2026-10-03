"""Polls for due campaigns. Safe to run inside the API process or as its own Railway service."""

import asyncio
import logging

from sqlalchemy import or_

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.base import utcnow
from app.models.campaign import Campaign
from app.models.enums import CampaignStatus
from app.services.campaigns.campaign_service import run_campaign_send

logger = logging.getLogger(__name__)


def process_due_campaigns() -> None:
    db = SessionLocal()
    try:
        now = utcnow()
        rows = (
            db.query(Campaign.id)
            .filter(
                or_(
                    (Campaign.status == CampaignStatus.scheduled.value) & (Campaign.scheduled_at <= now),
                    Campaign.status == CampaignStatus.sending.value,
                )
            )
            .all()
        )
        campaign_ids = [row[0] for row in rows]
    finally:
        db.close()

    for campaign_id in campaign_ids:
        try:
            run_campaign_send(campaign_id)
        except Exception:
            logger.exception("Campaign send failed for %s", campaign_id)


async def campaign_worker_loop(stop: asyncio.Event) -> None:
    settings = get_settings()
    while not stop.is_set():
        try:
            await asyncio.to_thread(process_due_campaigns)
        except Exception:
            logger.exception("Campaign worker iteration failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.campaign_poll_seconds)
        except TimeoutError:
            continue
