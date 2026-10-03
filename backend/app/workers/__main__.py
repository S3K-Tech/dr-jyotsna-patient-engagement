import asyncio

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.campaign_worker import campaign_worker_loop


def main() -> None:
    configure_logging()
    get_settings().validate_runtime()
    asyncio.run(campaign_worker_loop(asyncio.Event()))


if __name__ == "__main__":
    main()
