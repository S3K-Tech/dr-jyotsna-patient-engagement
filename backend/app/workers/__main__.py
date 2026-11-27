import asyncio

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.campaign_worker import campaign_worker_loop
from app.workers.feedback_worker import feedback_worker_loop
from app.workers.reminder_worker import reminder_worker_loop


async def _run() -> None:
    stop = asyncio.Event()
    await asyncio.gather(
        campaign_worker_loop(stop),
        reminder_worker_loop(stop),
        feedback_worker_loop(stop),
    )


def main() -> None:
    configure_logging()
    get_settings().validate_runtime()
    asyncio.run(_run())


if __name__ == "__main__":
    main()
