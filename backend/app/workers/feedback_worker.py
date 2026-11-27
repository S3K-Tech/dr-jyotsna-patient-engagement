"""Polls for due post-appointment feedback requests. Shares the campaign worker process."""

import asyncio
import logging

from app.core.config import get_settings
from app.services.appointments.feedback_service import process_due_feedback

logger = logging.getLogger(__name__)


async def feedback_worker_loop(stop: asyncio.Event) -> None:
    settings = get_settings()
    while not stop.is_set():
        try:
            await asyncio.to_thread(process_due_feedback)
        except Exception:
            logger.exception("Feedback worker iteration failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.campaign_poll_seconds)
        except TimeoutError:
            continue
