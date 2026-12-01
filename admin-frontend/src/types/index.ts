export type Patient = {
  id: string;
  name: string;
  phone_number: string;
  email: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  last_interaction_at: string | null;
  whatsapp_opt_in: boolean;
  is_primary_contact: boolean;
  date_of_birth: string | null;
  gender: string | null;
  age: number | null;
  age_recorded_on: string | null;
  address: string | null;
  city: string | null;
  source: string | null;
  review_reason: string | null;
  segments: string[];
  consent: {
    channel: string;
    opted_in: boolean;
    consent_source: string | null;
    consent_timestamp: string | null;
    opted_out_at: string | null;
  } | null;
  send_eligibility?: SendEligibility | null;
};

export type SendBlock = { code: string; message: string };

/** The backend's sending decision. The page shows this rather than re-deriving consent. */
export type SendEligibility = {
  consent_state: "opted_in" | "opted_out" | "no_opt_in";
  phone_opted_out: boolean;
  opted_out_on_other_record: boolean;
  campaigns_allowed: boolean;
  campaign_blocks: SendBlock[];
  reminders_allowed: boolean;
  reminder_blocks: SendBlock[];
  replies_allowed: boolean;
  reply_blocks: SendBlock[];
};

export type PatientFilterOption = { value: string; count: number };

export type PatientFilterOptions = {
  cities: PatientFilterOption[];
  genders: PatientFilterOption[];
  statuses: PatientFilterOption[];
  age_known: number;
  age_unknown: number;
  age_min: number | null;
  age_max: number | null;
};

export type ContentItem = {
  id: string;
  title: string;
  description: string;
  language: string;
  category: string;
  media_type: string;
  mime_type: string | null;
  original_filename: string | null;
  preview_url: string | null;
  created_at: string;
};

export type TemplateItem = {
  id: string;
  name: string;
  language: string;
  category: string;
  status: string;
  meta_template_id: string | null;
  body_preview: string;
  /** Derived from Meta template components: 'none' | 'image' | 'video' | 'document' */
  header_type: string;
};


export type AudiencePreview = {
  matching: number;
  eligible: number;
  opted_out: number;
  no_opt_in: number;
  inactive: number;
  not_primary: number;
  invalid_phone: number;
  duplicate_phone: number;
  cost: {
    available: boolean;
    currency: string | null;
    unit_price: string | null;
    recipients: number;
    total: string | null;
    reason: string | null;
  };
  items: Array<{
    id: string;
    name: string;
    phone_number: string;
    eligible: boolean;
    selected: boolean;
    exclusion: string | null;
  }>;
  total: number;
  limit: number;
  offset: number;
};

export type Campaign = {
  id: string;
  name: string;
  campaign_type: string;
  message_text: string | null;
  content_id: string | null;
  whatsapp_template_id: string | null;
  audience_type: string;
  scheduled_at: string | null;
  status: string;
  created_at: string;
  failure_reason: string | null;
  total_recipients?: number;
  sent?: number;
  queued?: number;
  sending?: number;
  awaiting_delivery?: number;
  delivered?: number;
  read?: number;
  failed?: number;
  unknown?: number;
  pending?: number;
  excluded?: number;
  replies?: number;
  delivery_rate?: number | null;
  read_rate?: number | null;
  recipients?: CampaignRecipientStatus[];
};

export type CampaignRecipientStatus = {
  patient_id: string;
  patient_name: string;
  status: string;
  status_label: string;
  has_whatsapp_message_id: boolean;
  error_message: string | null;
  sent_at: string | null;
  delivered_at: string | null;
  read_at: string | null;
  failed_at: string | null;
};

export type Conversation = {
  id: string;
  patient_id: string;
  patient_name: string;
  patient_phone: string;
  status: string;
  assigned_to: string | null;
  ai_enabled: boolean;
  attention_required: boolean;
  attention_reason: string | null;
  attention_at?: string | null;
  updated_at: string;
  last_message_at: string | null;
  last_inbound_at: string | null;
  last_patient_message: string;
  last_message?: string;
  last_message_sender?: string | null;
  unread?: boolean;
  service_window_open?: boolean;
  replies_allowed?: boolean;
  reply_block?: SendBlock | null;
  next_appointment?: ConversationAppointment | null;
  reply_delivery?: "live" | "dry_run" | string;
  messages: Array<{
    id: string;
    sender: string;
    message_type: string;
    content: string;
    ai_generated: boolean;
    created_at: string;
    delivery_status?: string | null;
    delivery_note?: string | null;
  }>;
  faq_matches?: FaqMatch[];
};

export type ConversationAppointment = {
  id: string;
  appointment_type: string;
  custom_type_name: string;
  start_time: string;
  status: string;
};

export type ConversationActivity = {
  id: string;
  patient_name: string;
  patient_phone: string;
  last_message: string;
  last_message_at: string | null;
  attention_required: boolean;
  unread: boolean;
};

export type FaqMatch = {
  match_kind: string;
  match_reason: string | null;
  faq_slug: string | null;
  faq_question: string | null;
  answer_sent: boolean;
  created_at: string;
};

export type AttentionItem = {
  id: string;
  patient_name: string;
  patient_phone: string;
  reason: string;
  reason_label: string;
  last_message: string;
  last_message_at: string | null;
  attention_at?: string | null;
  status: string;
  ai_enabled?: boolean;
};

export type ConversationOverview = {
  faq_conversations: number;
  resolved_automatically: number;
  needs_attention: number;
  human_conversations: number;
  resolved: number;
  attention_items: AttentionItem[];
  active_today?: number;
  new_today?: number;
  incoming_today?: number;
  awaiting_staff_reply?: number;
  resolved_today?: number;
  today_items?: ConversationActivity[];
  reply_delivery?: string;
};

export type FaqItem = {
  id: string;
  slug: string;
  category: string;
  question: string;
  short_label: string;
  summary: string;
  read_more: string;
  answer: string;
  verification_required: boolean;
  verification_resolved: boolean;
  keywords: string[];
  display_order: number;
  active: boolean;
  follow_up_slugs: string[];
  needs_review: boolean;
  answer_status: FaqAnswerStatus;
  shown_to_patients: boolean;
  created_at: string;
  updated_at: string;
};

export type FaqAnswerStatus = "needs_answer" | "needs_review" | "approved";

export type FaqPreview = {
  messages: Array<{ body: string; options: string[] }>;
};

export type FaqTestResult = {
  match_kind: string;
  match_reason: string | null;
  faq_slug: string | null;
  faq_question: string | null;
  would_send: boolean;
  messages: Array<{ body: string; options: string[] }>;
};

export const FAQ_CATEGORIES = [
  ["top_questions", "Top questions"],
  ["rhinoplasty", "Rhinoplasty"],
  ["ent", "ENT"],
  ["ear", "Ear treatments"],
  ["sinus", "Sinus treatments"],
  ["allergy", "Allergy treatments"],
  ["pricing", "Pricing"],
  ["consultation", "Consultation"],
  ["special", "Special questions"],
  ["candidacy", "Candidacy and expectations"],
  ["cosmetic_functional", "Cosmetic and functional"],
  ["preservation_revision", "Preservation and revision"],
  ["preparation_recovery", "Preparation, recovery, and aftercare"],
  ["costs", "Consultation and procedure costs"],
  ["clinic", "Location, hours, and contact"],
  ["appointments", "Booking"],
] as const;

export const ATTENTION_REASONS: Record<string, string> = {
  human_requested: "Patient requested human assistance",
  faq_not_found: "Unanswered question",
  appointment_request: "Appointment request",
  appointment_cancel: "Appointment cancellation request",
  appointment_reschedule: "Appointment change request",
  appointment_details: "Appointment details request",
  medical_question: "Personal medical question",
  emergency: "Possible emergency",
  complaint: "Patient complaint",
  other: "Other",
};

export const CAMPAIGN_TYPE_LABELS: Record<string, string> = {
  educational: "Educational post",
  clinic_update: "Clinic update",
  marketing: "Marketing message",
};

export type Overview = {
  total_patients: number;
  whatsapp_opt_ins: number;
  active_campaigns: number;
  messages_sent: number;
  delivery_rate: number | null;
  read_rate: number | null;
  replies: number;
  recent_campaigns: Campaign[];
  campaign_performance: Campaign[];
};

export const CATEGORIES = [
  ["rhinoplasty", "Rhinoplasty"],
  ["ent_education", "ENT Education"],
  ["sinus", "Sinus"],
  ["ear_health", "Ear Health"],
  ["allergy", "Allergy"],
  ["vertigo", "Vertigo"],
  ["snoring_sleep_apnea", "Snoring & Sleep Apnea"],
  ["facial_aesthetic", "Facial Aesthetic Surgery"],
  ["clinic_updates", "Clinic Updates"],
] as const;

export const AUDIENCES = [
  ["all_opted_in", "All opted-in patients"],
  ["rhinoplasty_interested", "Rhinoplasty interested"],
  ["general_ent", "General ENT"],
  ["clinic_updates", "Clinic updates"],
] as const;

export function labelFor(options: readonly (readonly [string, string])[], value: string) {
  return options.find(([key]) => key === value)?.[1] ?? value;
}

export type AppointmentReminder = {
  window: "24h" | "1h" | string;
  status: "Scheduled" | "Sent" | "Delivered" | "Failed" | "Not applicable" | "Suppressed" | string;
  scheduled_for: string | null;
  sent_at: string | null;
  error_message: string | null;
  whatsapp_message_id: string | null;
};

export type AppointmentNotification = {
  id: string;
  event: "booked" | "confirmed" | "rescheduled" | "cancelled" | string;
  status: "Pending" | "Sent" | "Delivered" | "Failed" | "Not applicable" | "Suppressed" | string;
  sent_at: string | null;
  error_message: string | null;
  whatsapp_message_id: string | null;
  previous_start?: string | null;
  new_start?: string | null;
};

export const APPOINTMENT_NOTIFICATION_LABELS: Record<string, string> = {
  booked: "Appointment booked",
  confirmed: "Appointment confirmed",
  rescheduled: "Appointment rescheduled",
  cancelled: "Appointment cancelled",
};

export type ImportSummary = {
  total: number;
  new: number;
  safe_update: number;
  conflict: number;
  invalid: number;
  resolved_as_new: number;
  flagged_for_review: number;
  duplicates_skipped: number;
  awaiting_decision: number;
  to_create: number;
  to_update: number;
  to_skip: number;
  unchanged: number;
  rows_with_warnings: number;
  consent_grant: number;
  consent_withdraw: number;
  consent_review: number;
  consent_to_apply: number;
  consent_blocked_by_opt_out: number;
  shared_phone_rows: number;
  households: number;
  households_needing_contact: number;
  household_contacts_to_create: number;
  households_with_member_contact: number;
  issue_counts: Record<string, number>;
};

export type ImportHousehold = {
  phone: string;
  decision: "self" | "household_contact" | null;
  members: Array<{
    row_id: string;
    row_number: number;
    name: string | null;
    date_of_birth: string | null;
    gender: string | null;
    is_contact: boolean;
    needs_review: boolean;
  }>;
};

export type ImportBatch = {
  id: string;
  file_name: string;
  file_format: string;
  file_size: number;
  status: "uploaded" | "validated" | "committing" | "committed" | "failed" | "rolled_back" | "discarded" | string;
  source_columns: string[];
  column_mapping: Record<string, string>;
  options: { date_order?: string; allow_international?: boolean } | null;
  summary: ImportSummary | null;
  total_rows: number;
  processed_rows: number;
  created_count: number;
  updated_count: number;
  unchanged_count: number;
  skipped_count: number;
  error_message: string | null;
  rollback_summary: { outcomes: Record<string, number>; kept_because: Record<string, number> } | null;
  target_fields: Record<string, string>;
  created_at: string;
  validated_at: string | null;
  confirmed_at: string | null;
  committed_at: string | null;
  rolled_back_at: string | null;
};

export type ImportIssue = { code: string; field: string; message: string; severity: string };

export type ImportRow = {
  id: string;
  row_number: number;
  classification: "new" | "safe_update" | "conflict" | "invalid" | null;
  resolution: string | null;
  result: string;
  consent_action: string | null;
  issues: ImportIssue[];
  preview: { name: string | null; phone: string | null; date_of_birth: string | null; gender: string | null; email: string | null } | null;
};

export type AppointmentFeedbackNotice = {
  status: string;
  sent_at: string | null;
  error_message: string | null;
  whatsapp_message_id: string | null;
};

export type Appointment = {
  id: string;
  patient_id: string;
  patient_name: string;
  patient_phone: string;
  appointment_type: string;
  custom_type_name?: string;
  start_time: string;
  end_time: string;
  status: string;
  notes: string;
  /** Optional; the API does not currently persist clinic site. */
  clinic_location?: string | null;
  calendar_event_id: string | null;
  created_at: string;
  updated_at: string;
  reminders?: AppointmentReminder[];
  notifications?: AppointmentNotification[];
  feedback?: AppointmentFeedbackNotice | null;
};

export const APPOINTMENT_TYPES = [
  ["ent_consultation", "ENT consultation"],
  ["rhinoplasty_consultation", "Rhinoplasty consultation"],
  ["follow_up", "Follow-up"],
  ["audiogram", "Audiogram"],
  ["post_op_visit", "Post-op visit"],
  ["allergy_test", "Allergy test"],
  ["hearing_aid_trial", "Hearing aid trial"],
  ["rhinoplasty_simulation", "Rhinoplasty simulation"],
  ["surgery", "Surgery"],
  ["other", "Other"],
] as const;

export const APPOINTMENT_STATUS_LABELS: Record<string, string> = {
  scheduled: "Scheduled",
  confirmed: "Confirmed",
  rescheduled: "Rescheduled",
  cancelled: "Cancelled",
  completed: "Completed",
  no_show: "No show",
};

export type AppointmentView = "all" | "today" | "upcoming" | "completed" | "cancelled";

export function appointmentTypeLabel(value: string, customTypeName?: string | null) {
  const custom = (customTypeName || "").trim();
  if (value === "other" && custom) return custom;
  return labelFor(APPOINTMENT_TYPES, value);
}

export function formatVisitDate(value: string) {
  return new Date(value).toLocaleDateString("en-GB", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function formatVisitTime(value: string) {
  return new Date(value).toLocaleTimeString("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "numeric",
    minute: "2-digit",
  });
}

export type ScheduleBlock = {
  id: string;
  kind: "unavailable" | "closure";
  start_time: string;
  end_time: string;
  reason: string;
};

export type AppointmentTypeSetting = {
  appointment_type: string;
  duration_minutes: number;
  buffer_before_minutes: number;
  buffer_after_minutes: number;
};
