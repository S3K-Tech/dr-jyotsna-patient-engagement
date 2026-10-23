"""Environment-backed settings. Secrets are never given default credentials."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_MARKERS = (
    "change-me",
    "replace-me",
    "replace-with",
    "local-dev",
    "changeme",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg2://engagement:engagement@localhost:5432/engagement"

    jwt_secret: str = Field(default="")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 12

    cors_origins: str = (
        "http://localhost:5173,"
        "http://localhost:3000,"
        "https://admin-frontend-production-6fb0.up.railway.app"
    )

    admin_email: str = ""
    admin_password: str = ""
    admin_name: str = "Clinic Admin"

    whatsapp_business_account_id: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_webhook_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_api_version: str = "v22.0"
    whatsapp_graph_base_url: str = "https://graph.facebook.com"
    whatsapp_send_delay_ms: int = 150
    whatsapp_max_retries: int = 3

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    storage_backend: str = "local"
    storage_local_path: str = "storage"
    storage_public_base_url: str = ""
    media_max_bytes: int = 16 * 1024 * 1024

    campaign_worker_enabled: bool = True
    campaign_poll_seconds: int = 15
    campaign_reply_window_hours: int = 168
    default_country_code: str = "91"
    # Consent columns stay out of patient imports until a verified consent source is mapped to patients.
    patient_import_consent_enabled: bool = False

    # Approved Meta UTILITY template for appointment reminders (not campaigns).
    whatsapp_appointment_reminder_template_name: str = ""
    whatsapp_appointment_reminder_template_language: str = "en"
    clinic_display_name: str = "Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalise_database_url(cls, value: str) -> str:
        """Rewrite bare postgres(ql):// URLs (e.g. from Railway) to use the
        explicit psycopg2 driver so SQLAlchemy never falls back to psycopg2
        detection that raises ModuleNotFoundError when psycopg2 is absent."""
        if isinstance(value, str):
            if value.startswith("postgres://"):
                value = "postgresql+psycopg2://" + value[len("postgres://"):]
            elif value.startswith("postgresql://"):
                value = "postgresql+psycopg2://" + value[len("postgresql://"):]
        return value

    @field_validator("whatsapp_api_version")
    @classmethod
    def version_has_prefix(cls, value: str) -> str:
        value = value.strip()
        if value and not value.startswith("v"):
            return f"v{value}"
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def whatsapp_configured(self) -> bool:
        return bool(
            self.whatsapp_phone_number_id.strip()
            and self.whatsapp_access_token.strip()
        )

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    def validate_runtime(self) -> None:
        if not self.jwt_secret or len(self.jwt_secret) < 32:
            raise RuntimeError("JWT_SECRET must be set and at least 32 characters.")
        if self.environment.lower() == "production":
            lowered = self.jwt_secret.lower()
            if any(marker in lowered for marker in _INSECURE_JWT_MARKERS):
                raise RuntimeError("Refusing to start in production with a placeholder JWT_SECRET.")
            if not self.whatsapp_app_secret.strip():
                raise RuntimeError("WHATSAPP_APP_SECRET is required in production.")
            if not self.whatsapp_webhook_verify_token.strip():
                raise RuntimeError("WHATSAPP_WEBHOOK_VERIFY_TOKEN is required in production.")
            if self.admin_password == "local-dev-only-change-me":
                raise RuntimeError("Refusing the local docker-compose admin password in production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
