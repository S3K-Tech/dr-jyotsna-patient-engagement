"""Polls for due appointment WhatsApp reminders. Shares the campaign worker process."""

import asyncio
import logging

from app.core.config import get_settings
from app.services.appointments.reminder_service import process_due_reminders

logger = logging.getLogger(__name__)


async def reminder_worker_loop(stop: asyncio.Event) -> None:
    settings = get_settings()
    while not stop.is_set():
        try:
            await asyncio.to_thread(process_due_reminders)
        except Exception:
            logger.exception("Reminder worker iteration failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.campaign_poll_seconds)
        except TimeoutError:
            continue
