from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    AppointmentStatus,
    AppointmentType,
    ClinicLocation,
    ConsultationSource,
    ConsultationStatus,
    AudienceType,
    CampaignType,
    ContentCategory,
    FaqCategory,
    TemplateStatus,
)


def _email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@") or " " in cleaned:
        raise ValueError("Enter a valid email address")
    return cleaned


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _email(value)


class AdminRead(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool = True
    permissions: list[str] = []

    model_config = ConfigDict(from_attributes=True)


class StaffCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=10, max_length=200)
    permissions: list[str] | None = None
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _email(value)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Enter the receptionist's name")
        return cleaned


class StaffUpdate(BaseModel):
    email: str | None = Field(default=None, min_length=3, max_length=255)
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=10, max_length=200)
    permissions: list[str] | None = None
    is_active: bool | None = None
    role: str | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _email(value)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Enter the receptionist's name")
        return cleaned


class StaffList(BaseModel):
    items: list[AdminRead]
    total: int


class OptInRead(BaseModel):
    channel: str
    opted_in: bool
    consent_source: str | None
    consent_timestamp: datetime | None
    opted_out_at: datetime | None


class PatientCreate(BaseModel):
    """A person added by staff. Consent is stored only when opt_in is explicitly true.

    `name` remains for existing callers. The clinic form sends given_name and surname,
    which are stored together in the single name column. Age is never turned into a date of birth.
    """

    name: str | None = Field(default=None, max_length=255)
    given_name: str | None = Field(default=None, max_length=120)
    surname: str | None = Field(default=None, max_length=120)
    phone_number: str = Field(min_length=8, max_length=32)
    email: str | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    gender: str | None = Field(default=None, max_length=16)
    address: str | None = Field(default=None, max_length=1000)
    city: str | None = Field(default=None, max_length=120)
    segment_slugs: list[str] = []
    opt_in: bool = False
    consent_source: str | None = Field(default=None, max_length=120)
    confirm_shared_phone: bool = False

    @field_validator("name", "given_name", "surname", "city", "consent_source")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

    @field_validator("address")
    @classmethod
    def strip_address(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _email(value)

    @field_validator("gender")
    @classmethod
    def clean_gender(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().lower()
        if cleaned not in {"female", "male", "transgender", "other"}:
            raise ValueError("Gender must be female, male, transgender, or other.")
        return cleaned

    @field_validator("segment_slugs")
    @classmethod
    def known_segments(cls, value: list[str]) -> list[str]:
        allowed = {item.value for item in AudienceType if item != AudienceType.all_opted_in}
        if any(slug not in allowed for slug in value):
            raise ValueError("Segments must be communication preferences, not medical conditions")
        return value

    @model_validator(mode="after")
    def name_and_consent(self):
        given = self.given_name or ""
        family = self.surname or ""
        if given or family:
            if not given:
                raise ValueError("Given name is required.")
            if not any(char.isalpha() for char in given):
                raise ValueError("Enter the patient's given name using letters.")
            display = " ".join(part for part in (given, family) if part)
        else:
            display = self.name or ""
        if not display:
            raise ValueError("Given name is required.")
        if not any(char.isalpha() for char in display):
            raise ValueError("Enter the patient's name using letters.")
        if len(display) > 255:
            raise ValueError("Name is too long.")
        if self.opt_in:
            if not self.consent_source:
                raise ValueError("Record where WhatsApp consent was collected.")
        else:
            # A source without an explicit yes must not be stored as consent.
            self.consent_source = None
        return self


class PatientUpdate(BaseModel):
    """Profile fields only. WhatsApp consent has its own endpoints, so consent fields are rejected here."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    phone_number: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    age: int | None = Field(default=None, ge=0, le=130)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=16)
    address: str | None = Field(default=None, max_length=1000)
    city: str | None = Field(default=None, max_length=120)
    status: str | None = None
    segment_slugs: list[str] | None = None
    confirm_shared_phone: bool = False
    expected_updated_at: datetime | None = None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _email(value)

    @field_validator("status")
    @classmethod
    def known_status(cls, value: str | None) -> str | None:
        if value is not None and value not in {"active", "inactive"}:
            raise ValueError("Status must be active or inactive")
        return value

    @field_validator("segment_slugs")
    @classmethod
    def known_segments(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        allowed = {item.value for item in AudienceType if item != AudienceType.all_opted_in}
        if any(slug not in allowed for slug in value):
            raise ValueError("Unknown segment")
        return value


class OptInRequest(BaseModel):
    consent_source: str = Field(min_length=3, max_length=120)
    resubscribe: bool = False
    evidence: str | None = Field(default=None, max_length=1000)


class SendBlockRead(BaseModel):
    code: str
    message: str


class SendEligibilityRead(BaseModel):
    consent_state: str
    phone_opted_out: bool
    opted_out_on_other_record: bool
    campaigns_allowed: bool
    campaign_blocks: list[SendBlockRead]
    reminders_allowed: bool
    reminder_blocks: list[SendBlockRead]
    replies_allowed: bool
    reply_blocks: list[SendBlockRead]


class PatientRead(BaseModel):
    id: str
    name: str
    phone_number: str
    email: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    last_interaction_at: datetime | None
    whatsapp_opt_in: bool
    segments: list[str]
    consent: OptInRead | None
    is_primary_contact: bool = True
    date_of_birth: date | None = None
    gender: str | None = None
    age: int | None = None
    age_recorded_on: date | None = None
    address: str | None = None
    city: str | None = None
    source: str | None = None
    review_reason: str | None = None
    send_eligibility: SendEligibilityRead | None = None


class PatientList(BaseModel):
    items: list[PatientRead]
    total: int


class PatientLookup(BaseModel):
    """Whether this name and phone already belong to one patient. Other names on the phone are not a match."""

    phone_number: str
    patient_id: str | None = None
    name: str | None = None
    others_on_phone: int = 0


class PatientFilterOption(BaseModel):
    value: str
    count: int


class PatientFilterOptions(BaseModel):
    cities: list[PatientFilterOption]
    genders: list[PatientFilterOption]
    statuses: list[PatientFilterOption]
    age_known: int
    age_unknown: int
    age_min: int | None
    age_max: int | None


class ImportBatchRead(BaseModel):
    id: str
    file_name: str
    file_hash: str
    file_format: str
    file_size: int
    status: str
    uploaded_by: str | None
    source_columns: list[str]
    column_mapping: dict[str, str] | None
    options: dict | None
    summary: dict | None
    total_rows: int
    processed_rows: int
    created_count: int
    updated_count: int
    unchanged_count: int
    skipped_count: int
    created_at: datetime
    validated_at: datetime | None
    confirmed_by: str | None
    confirmed_at: datetime | None
    committed_at: datetime | None
    rolled_back_at: datetime | None
    rollback_summary: dict | None
    error_message: str | None
    target_fields: dict[str, str] = {}

    model_config = ConfigDict(from_attributes=True)


class ImportValidateRequest(BaseModel):
    mapping: dict[str, str]
    date_order: str = Field(default="auto", pattern="^(auto|dmy|mdy)$")
    allow_international: bool = False


class ImportCommitRequest(BaseModel):
    confirm: bool
    expected_create: int = Field(ge=0)
    expected_update: int = Field(ge=0)


class ImportConfirmRequest(BaseModel):
    confirm: bool


class ImportResolutionRequest(BaseModel):
    resolution: str = Field(pattern="^(skip|import_as_new|undecided)$")


class ImportBulkConfirmRequest(BaseModel):
    confirm: bool = False
    expected: int = Field(ge=0)


class ImportHouseholdContactRequest(BaseModel):
    phone: str = Field(min_length=4, max_length=20)
    row_id: str | None = Field(default=None, max_length=36)
    household_contact: bool = False


class ImportHouseholdMember(BaseModel):
    row_id: str
    row_number: int
    name: str | None
    date_of_birth: str | None
    gender: str | None
    is_contact: bool
    needs_review: bool


class ImportHousehold(BaseModel):
    phone: str
    decision: str | None
    members: list[ImportHouseholdMember]


class ImportHouseholdList(BaseModel):
    items: list[ImportHousehold]
    total: int


class ImportRowRead(BaseModel):
    id: str
    row_number: int
    classification: str | None
    resolution: str | None
    result: str
    consent_action: str | None
    issues: list[dict]
    preview: dict | None


class ImportRowList(BaseModel):
    items: list[ImportRowRead]
    total: int


class ContentRead(BaseModel):
    id: str
    title: str
    description: str
    language: str
    category: str
    media_type: str
    mime_type: str | None
    original_filename: str | None
    preview_url: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ContentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    language: str | None = Field(default=None, max_length=16)
    category: ContentCategory | None = None


class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    language: str = Field(min_length=2, max_length=16)
    category: str = ""
    status: TemplateStatus = TemplateStatus.pending
    meta_template_id: str | None = None
    body_preview: str = ""


def _header_type_from_components(components) -> str:
    """Return the header media type expected by this template.

    Returns one of: 'none', 'image', 'video', 'document'.
    """
    if not isinstance(components, list):
        return "none"
    for item in components:
        if not isinstance(item, dict):
            continue
        if str(item.get("type") or "").upper() == "HEADER":
            fmt = str(item.get("format") or "").upper()
            if fmt in {"IMAGE", "VIDEO", "DOCUMENT"}:
                return fmt.lower()
    return "none"


class TemplateRead(BaseModel):
    id: str
    name: str
    language: str
    category: str
    status: str
    meta_template_id: str | None
    body_preview: str
    header_type: str = "none"  # 'none' | 'image' | 'video' | 'document'
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def from_orm_with_header(cls, row: object) -> "TemplateRead":
        components = getattr(row, "components", None)
        data = cls.model_validate(row)
        data.header_type = _header_type_from_components(components)
        return data


class AudienceFiltersIn(BaseModel):
    search: str = ""
    opted_in_only: bool = True
    active_only: bool = True
    segment: str | None = None
    registered_from: date | None = None
    registered_to: date | None = None
    last_visit_from: date | None = None
    last_visit_to: date | None = None
    appointment: Literal["upcoming", "none"] | None = None


class AudienceSpecIn(BaseModel):
    mode: Literal["manual", "matching"]
    patient_ids: list[str] = Field(default_factory=list)
    excluded_patient_ids: list[str] = Field(default_factory=list)
    filters: AudienceFiltersIn = Field(default_factory=AudienceFiltersIn)


class AudiencePreviewRequest(AudienceSpecIn):
    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    campaign_type: CampaignType = CampaignType.educational
    message_text: str | None = Field(default=None, max_length=600)
    content_id: str | None = None
    whatsapp_template_id: str
    audience_type: AudienceType = AudienceType.all_opted_in
    patient_ids: list[str] | None = None
    audience: AudienceSpecIn | None = None


class CampaignSchedule(BaseModel):
    scheduled_at: datetime


class CampaignRead(BaseModel):
    id: str
    name: str
    campaign_type: str
    message_text: str | None
    content_id: str | None
    whatsapp_template_id: str | None
    audience_type: str
    scheduled_at: datetime | None
    status: str
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failure_reason: str | None

    model_config = ConfigDict(from_attributes=True)


class CampaignRecipientStatus(BaseModel):
    patient_id: str
    patient_name: str
    status: str
    status_label: str
    has_whatsapp_message_id: bool
    error_message: str | None = None
    sent_at: datetime | None = None
    delivered_at: datetime | None = None
    read_at: datetime | None = None
    failed_at: datetime | None = None


class CampaignDetail(CampaignRead):
    total_recipients: int = 0
    sent: int = 0
    queued: int = 0
    sending: int = 0
    awaiting_delivery: int = 0
    delivered: int = 0
    read: int = 0
    failed: int = 0
    unknown: int = 0
    pending: int = 0
    excluded: int = 0
    replies: int = 0
    delivery_rate: float | None = None
    read_rate: float | None = None
    recipients: list[CampaignRecipientStatus] = Field(default_factory=list)


class ReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4096)


class ConversationMessageRead(BaseModel):
    id: str
    sender: str
    message_type: str
    content: str
    ai_generated: bool
    created_at: datetime
    delivery_status: str | None = None
    delivery_note: str | None = None


class ConversationAppointmentRead(BaseModel):
    id: str
    appointment_type: str
    custom_type_name: str = ""
    start_time: datetime
    status: str


class ConversationActivityItem(BaseModel):
    id: str
    patient_name: str
    patient_phone: str
    last_message: str
    last_message_at: datetime | None
    attention_required: bool = False
    unread: bool = False


class FaqMatchRead(BaseModel):
    """Match result only. The patient's wording is not included."""

    match_kind: str
    match_reason: str | None = None
    faq_slug: str | None = None
    faq_question: str | None = None
    answer_sent: bool
    created_at: datetime


class ConversationRead(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    patient_phone: str
    status: str
    assigned_to: str | None
    ai_enabled: bool
    attention_required: bool = False
    attention_reason: str | None = None
    attention_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None
    last_inbound_at: datetime | None
    last_patient_message: str = ""
    last_message: str = ""
    last_message_sender: str | None = None
    unread: bool = False
    messages: list[ConversationMessageRead] = []
    faq_matches: list[FaqMatchRead] = []
    service_window_open: bool = False
    replies_allowed: bool = False
    reply_block: SendBlockRead | None = None
    next_appointment: ConversationAppointmentRead | None = None
    reply_delivery: str = "dry_run"


class ConversationList(BaseModel):
    items: list[ConversationRead]
    total: int


class AttentionItem(BaseModel):
    id: str
    patient_name: str
    patient_phone: str
    reason: str
    reason_label: str
    last_message: str
    last_message_at: datetime | None
    attention_at: datetime | None = None
    status: str
    ai_enabled: bool = True


class ConversationOverview(BaseModel):
    faq_conversations: int
    resolved_automatically: int
    needs_attention: int
    human_conversations: int
    resolved: int = 0
    attention_items: list[AttentionItem]
    active_today: int = 0
    new_today: int = 0
    incoming_today: int = 0
    awaiting_staff_reply: int = 0
    resolved_today: int = 0
    today_items: list[ConversationActivityItem] = []
    reply_delivery: str = "dry_run"


class FaqWrite(BaseModel):
    category: FaqCategory
    question: str = Field(min_length=3, max_length=255)
    short_label: str = Field(default="", max_length=24)
    summary: str = Field(default="", max_length=2000)
    read_more: str = Field(default="", max_length=4000)
    answer: str = Field(default="", max_length=4000)
    keywords: list[str] = []
    display_order: int = 0
    active: bool = True
    follow_up_slugs: list[str] = []
    approved: bool | None = None


class FaqUpdate(BaseModel):
    category: FaqCategory | None = None
    question: str | None = Field(default=None, min_length=3, max_length=255)
    short_label: str | None = Field(default=None, max_length=24)
    summary: str | None = Field(default=None, max_length=2000)
    read_more: str | None = Field(default=None, max_length=4000)
    answer: str | None = Field(default=None, max_length=4000)
    verification_resolved: bool | None = None
    keywords: list[str] | None = None
    display_order: int | None = None
    active: bool | None = None
    follow_up_slugs: list[str] | None = None
    approved: bool | None = None


class FaqRead(BaseModel):
    id: str
    slug: str
    category: str
    question: str
    short_label: str
    summary: str = ""
    read_more: str = ""
    answer: str
    verification_required: bool = False
    verification_resolved: bool = False
    keywords: list[str]
    display_order: int
    active: bool
    follow_up_slugs: list[str]
    needs_review: bool
    answer_status: str
    shown_to_patients: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FaqReorder(BaseModel):
    ids: list[str] = Field(min_length=1)


class FaqPreviewMessage(BaseModel):
    body: str
    options: list[str] = []


class FaqPreview(BaseModel):
    messages: list[FaqPreviewMessage]


class FaqTestRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class FaqTestResult(BaseModel):
    match_kind: str
    match_reason: str | None = None
    faq_slug: str | None = None
    faq_question: str | None = None
    would_send: bool
    messages: list[FaqPreviewMessage]


class AppointmentCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=36)
    appointment_type: AppointmentType
    custom_type_name: str = Field(default="", max_length=80)
    start_time: datetime
    end_time: datetime
    notes: str = Field(default="", max_length=4000)
    clinic_location: ClinicLocation = ClinicLocation.new_clinic
    status: AppointmentStatus = AppointmentStatus.scheduled
    consultation_request_id: str | None = Field(default=None, max_length=36)

    @field_validator("custom_type_name")
    @classmethod
    def clean_custom_type_name(cls, value: str) -> str:
        return " ".join(value.split())


class AppointmentUpdate(BaseModel):
    patient_id: str | None = Field(default=None, min_length=1, max_length=36)
    appointment_type: AppointmentType | None = None
    custom_type_name: str | None = Field(default=None, max_length=80)
    start_time: datetime | None = None
    end_time: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)
    clinic_location: ClinicLocation | None = None
    status: AppointmentStatus | None = None

    @field_validator("custom_type_name")
    @classmethod
    def clean_custom_type_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return " ".join(value.split())


class AppointmentReminderRead(BaseModel):
    window: str
    status: str
    scheduled_for: datetime | None = None
    sent_at: datetime | None = None
    error_message: str | None = None
    whatsapp_message_id: str | None = None


class AppointmentNotificationRead(BaseModel):
    id: str
    event: str
    status: str
    sent_at: datetime | None = None
    error_message: str | None = None
    whatsapp_message_id: str | None = None
    previous_start: datetime | None = None
    new_start: datetime | None = None


class AppointmentFeedbackNotice(BaseModel):
    status: str
    sent_at: datetime | None = None
    error_message: str | None = None
    whatsapp_message_id: str | None = None


class AppointmentRead(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    patient_phone: str
    appointment_type: str
    custom_type_name: str = ""
    start_time: datetime
    end_time: datetime
    status: str
    notes: str
    clinic_location: str
    calendar_event_id: str | None
    created_at: datetime
    updated_at: datetime
    reminders: list[AppointmentReminderRead] = []
    notifications: list[AppointmentNotificationRead] = []
    feedback: AppointmentFeedbackNotice | None = None


class AppointmentList(BaseModel):
    items: list[AppointmentRead]
    total: int


class AppointmentTypeSettingRead(BaseModel):
    appointment_type: str
    duration_minutes: int
    buffer_before_minutes: int
    buffer_after_minutes: int


class AppointmentTypeSettingUpdate(BaseModel):
    duration_minutes: int = Field(ge=5, le=480)
    buffer_before_minutes: int = Field(ge=0, le=720)
    buffer_after_minutes: int = Field(ge=0, le=720)


class ScheduleBlockCreate(BaseModel):
    kind: str = Field(pattern="^(unavailable|closure)$")
    start_time: datetime
    end_time: datetime
    reason: str = Field(default="", max_length=4000)


class ScheduleBlockRead(BaseModel):
    id: str
    kind: str
    start_time: datetime
    end_time: datetime
    reason: str


class ScheduleBlockList(BaseModel):
    items: list[ScheduleBlockRead]


class ConsultationRequestCreate(BaseModel):
    patient_id: str | None = Field(default=None, max_length=36)
    name: str | None = Field(default=None, max_length=255)
    phone_number: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    service: AppointmentType | None = None
    concern: str = Field(min_length=1, max_length=4000)
    preferred_timing: str = Field(default="", max_length=255)
    source: ConsultationSource = ConsultationSource.staff
    status: ConsultationStatus = ConsultationStatus.new
    conversation_id: str | None = Field(default=None, max_length=36)
    appointment_id: str | None = Field(default=None, max_length=36)
    notes: str = Field(default="", max_length=4000)

    @field_validator("patient_id", "name", "phone_number", "conversation_id", "appointment_id")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        return _email(cleaned)

    @field_validator("concern", "preferred_timing", "notes")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return " ".join(value.split())


class ConsultationRequestUpdate(BaseModel):
    patient_id: str | None = Field(default=None, max_length=36)
    name: str | None = Field(default=None, max_length=255)
    phone_number: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    service: AppointmentType | None = None
    concern: str | None = Field(default=None, max_length=4000)
    preferred_timing: str | None = Field(default=None, max_length=255)
    source: ConsultationSource | None = None
    status: ConsultationStatus | None = None
    conversation_id: str | None = Field(default=None, max_length=36)
    appointment_id: str | None = Field(default=None, max_length=36)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("name", "phone_number", "concern", "preferred_timing", "notes")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return " ".join(value.split())

    @field_validator("patient_id", "conversation_id", "appointment_id")
    @classmethod
    def blank_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        return _email(cleaned)


class ConsultationRequestRead(BaseModel):
    id: str
    patient_id: str | None
    name: str
    phone_number: str
    email: str | None
    service: str | None
    concern: str
    preferred_timing: str
    source: str
    status: str
    conversation_id: str | None
    appointment_id: str | None
    notes: str
    created_at: datetime
    updated_at: datetime


class ConsultationRequestList(BaseModel):
    items: list[ConsultationRequestRead]
    total: int


class ConsultationPatientCreate(BaseModel):
    """Create or reuse a chart for one request. Consent is never granted by this call."""

    confirm_shared_phone: bool = False


class FeedbackSubmit(BaseModel):
    rating: Any = None
    comments: str | None = None


class FeedbackSummaryRead(BaseModel):
    total_responses: int
    average_rating: float | None
    distribution: dict[str, int]
    unanswered: int


class FeedbackRead(BaseModel):
    id: str
    appointment_id: str
    patient_id: str
    patient_name: str
    patient_phone: str
    appointment_type: str
    custom_type_name: str = ""
    appointment_start: datetime
    rating: int | None
    comments: str | None
    request_status: str
    delivery_status: str
    sent_at: datetime | None
    submitted_at: datetime | None
    scheduled_for: datetime
    error_message: str | None
    created_at: datetime


class FeedbackList(BaseModel):
    items: list[FeedbackRead]
    total: int
    summary: FeedbackSummaryRead
