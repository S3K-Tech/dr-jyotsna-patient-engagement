"""Logging setup. Access tokens and API keys must never be passed to log calls."""

import logging

from app.core.config import get_settings

_REDACT_MARKERS = ("access_token", "authorization", "api_key", "app_secret", "jwt")


class SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage().lower()
        if any(marker in message for marker in _REDACT_MARKERS):
            record.msg = "Log line redacted because it referenced a secret field."
            record.args = ()
        return True


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.getLogger().addFilter(SecretRedactionFilter())
    # HTTP client libraries can echo request headers at DEBUG.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
