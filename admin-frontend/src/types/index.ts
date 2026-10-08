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
  segments: string[];
  consent: {
    channel: string;
    opted_in: boolean;
    consent_source: string | null;
    consent_timestamp: string | null;
    opted_out_at: string | null;
  } | null;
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
  delivered?: number;
  read?: number;
  failed?: number;
  replies?: number;
  delivery_rate?: number | null;
  read_rate?: number | null;
};

export type Conversation = {
  id: string;
  patient_id: string;
  patient_name: string;
  patient_phone: string;
  status: string;
  assigned_to: string | null;
  attention_required: boolean;
  attention_reason: string | null;
  updated_at: string;
  last_message_at: string | null;
  last_inbound_at: string | null;
  last_patient_message: string;
  messages: Array<{
    id: string;
    sender: string;
    message_type: string;
    content: string;
    ai_generated: boolean;
    created_at: string;
  }>;
};

export type AttentionItem = {
  id: string;
  patient_name: string;
  patient_phone: string;
  reason: string;
  reason_label: string;
  last_message: string;
  last_message_at: string | null;
  status: string;
};

export type ConversationOverview = {
  faq_conversations: number;
  resolved_automatically: number;
  needs_attention: number;
  human_conversations: number;
  resolved: number;
  attention_items: AttentionItem[];
};

export type FaqItem = {
  id: string;
  slug: string;
  category: string;
  question: string;
  short_label: string;
  answer: string;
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

export const FAQ_CATEGORIES = [
  ["rhinoplasty", "Rhinoplasty"],
  ["ent", "ENT"],
  ["consultation", "Consultation"],
  ["clinic", "Clinic"],
  ["appointments", "Appointments"],
] as const;

export const ATTENTION_REASONS: Record<string, string> = {
  human_requested: "Patient requested human assistance",
  faq_not_found: "FAQ not found",
  appointment_request: "Appointment request",
  medical_question: "Personal medical question",
  emergency: "Possible emergency",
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
  window: "24h" | "2h" | string;
  status: "Scheduled" | "Sent" | "Delivered" | "Failed" | "Not applicable" | string;
  scheduled_for: string | null;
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
  start_time: string;
  end_time: string;
  status: string;
  notes: string;
  calendar_event_id: string | null;
  created_at: string;
  updated_at: string;
  reminders?: AppointmentReminder[];
};

export const APPOINTMENT_TYPES = [
  ["ent_consultation", "ENT consultation"],
  ["rhinoplasty_consultation", "Rhinoplasty consultation"],
  ["follow_up", "Follow-up"],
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

export function appointmentTypeLabel(value: string) {
  return labelFor(APPOINTMENT_TYPES, value);
}

export function formatVisitDate(value: string) {
  return new Date(value).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function formatVisitTime(value: string) {
  return new Date(value).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
  });
}
