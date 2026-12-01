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
    # Optional estimate only. Empty means the campaign UI shows that pricing is not configured.
    # These values are never used to bill anyone or to call WhatsApp.
    whatsapp_campaign_unit_price: str = ""
    whatsapp_campaign_currency: str = ""
    campaign_reply_window_hours: int = 168
    default_country_code: str = "91"
    # Consent columns stay out of patient imports until a verified consent source is mapped to patients.
    patient_import_consent_enabled: bool = False

    # Approved Meta UTILITY template for appointment reminders (not campaigns).
    # Both windows use it unless a window-specific name below is set.
    # An explicit empty value disables reminders: they are recorded as failed.
    whatsapp_appointment_reminder_template_name: str = "appointment_reminder"
    whatsapp_appointment_reminder_24h_template_name: str = ""
    whatsapp_appointment_reminder_1h_template_name: str = ""
    whatsapp_appointment_reminder_template_language: str = "en"
    # live contacts Meta. Any other value, including empty, records a dry run.
    whatsapp_reminder_delivery: str = ""
    # Approved Meta UTILITY templates for appointment lifecycle notices.
    # An explicit empty value means the notice is recorded as failed and WhatsApp
    # is not contacted. This app does not create or submit these templates.
    whatsapp_appointment_booked_template_name: str = "appointment_booked"
    whatsapp_appointment_confirmed_template_name: str = "appointment_confirmed"
    whatsapp_appointment_rescheduled_template_name: str = "appointment_rescheduled"
    whatsapp_appointment_cancelled_template_name: str = "appointment_cancelled"
    whatsapp_appointment_lifecycle_template_language: str = "en"
    # live contacts Meta. Any other value, including empty, records a dry run.
    # Unlike reminders, production does not send these until this is set to live.
    whatsapp_lifecycle_delivery: str = ""
    # When set, appointment WhatsApp notices go only to these numbers.
    # Comma-separated. Other patients stay booked and the notice is suppressed.
    whatsapp_test_recipients: str = ""
    # Staff free-form conversation replies. live contacts Meta. Any other value,
    # including empty, records a dry run and does not send. FAQ chatbot replies
    # still use MetaWhatsAppService directly and are unchanged by this flag.
    whatsapp_reply_delivery: str = ""
    # Approved Meta template for a post-visit feedback request.
    # Empty, missing, or unapproved means the request is recorded as failed
    # and WhatsApp is not contacted. This app does not create or submit templates.
    # Stays empty until appointment_feedback is approved in Meta.
    # Body: {{1}} patient first name, or no variables.
    # Buttons: one URL button whose only variable is {{1}}, the private feedback token.
    whatsapp_appointment_feedback_template_name: str = ""
    whatsapp_appointment_feedback_template_language: str = "en"
    # live contacts Meta. Any other value, including empty, records a dry run.
    whatsapp_feedback_delivery: str = ""
    # Kept so older environments still load. Marking a visit completed sends
    # the request immediately; this delay is not applied.
    whatsapp_feedback_delay_hours: float = Field(default=2, ge=0, le=168)
    # How long the private feedback link works after the request is sent.
    feedback_link_valid_hours: int = Field(default=168, ge=1, le=24 * 90)
    clinic_display_name: str = "Dr. Jyotsna Jagtap ENT Hospital & Rhinoplasty Center"
    clinic_contact_phone: str = ""
    clinic_visit_instructions: str = ""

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

    @field_validator("whatsapp_feedback_delay_hours", mode="before")
    @classmethod
    def _blank_feedback_delay(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return 2
        return value

    @field_validator("feedback_link_valid_hours", mode="before")
    @classmethod
    def _blank_feedback_link_hours(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return 168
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
    def reminder_dry_run(self) -> bool:
        mode = self.whatsapp_reminder_delivery.strip().lower().replace("-", "_")
        return mode not in {"live", "send"}

    @property
    def lifecycle_dry_run(self) -> bool:
        mode = self.whatsapp_lifecycle_delivery.strip().lower().replace("-", "_")
        return mode not in {"live", "send"}

    @property
    def feedback_dry_run(self) -> bool:
        mode = self.whatsapp_feedback_delivery.strip().lower().replace("-", "_")
        return mode not in {"live", "send"}

    @property
    def reply_dry_run(self) -> bool:
        mode = self.whatsapp_reply_delivery.strip().lower().replace("-", "_")
        return mode not in {"live", "send"}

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
