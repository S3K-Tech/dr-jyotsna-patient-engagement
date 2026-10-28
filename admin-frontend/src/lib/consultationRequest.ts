import { APPOINTMENT_TYPES } from "../types";

export const CONSULTATION_STATUSES = [
  ["new", "New"],
  ["contacted", "Contacted"],
  ["scheduled", "Scheduled"],
  ["declined", "Declined"],
  ["withdrawn", "Withdrawn"],
] as const;

export const CONSULTATION_SOURCES = [
  ["staff", "Staff"],
  ["whatsapp", "WhatsApp"],
  ["website", "Website"],
] as const;

export type ConsultationStatus = (typeof CONSULTATION_STATUSES)[number][0];
export type ConsultationSource = (typeof CONSULTATION_SOURCES)[number][0];

export type ConsultationRequest = {
  id: string;
  patient_id: string | null;
  name: string;
  phone_number: string;
  email: string | null;
  service: string | null;
  concern: string;
  preferred_timing: string;
  source: string;
  status: string;
  conversation_id: string | null;
  appointment_id: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
};

export type ConsultationDraft = {
  patient_id: string;
  name: string;
  phone_number: string;
  email: string;
  service: string;
  concern: string;
  preferred_timing: string;
  source: ConsultationSource;
  notes: string;
};

export const EMPTY_DRAFT: ConsultationDraft = {
  patient_id: "",
  name: "",
  phone_number: "",
  email: "",
  service: "",
  concern: "",
  preferred_timing: "",
  source: "staff",
  notes: "",
};

const STATUS_VALUES = new Set<string>(CONSULTATION_STATUSES.map(([value]) => value));
const SOURCE_VALUES = new Set<string>(CONSULTATION_SOURCES.map(([value]) => value));
const SERVICE_VALUES = new Set<string>(APPOINTMENT_TYPES.map(([value]) => value));

export function consultationStatusLabel(value: string) {
  return CONSULTATION_STATUSES.find(([status]) => status === value)?.[1] ?? value.replaceAll("_", " ");
}

export function consultationSourceLabel(value: string) {
  return CONSULTATION_SOURCES.find(([source]) => source === value)?.[1] ?? value;
}

export function consultationServiceLabel(value: string | null) {
  if (!value) return "Not specified";
  return APPOINTMENT_TYPES.find(([service]) => service === value)?.[1] ?? value;
}

export function applyLinkedPatient(
  draft: ConsultationDraft,
  patient: { id: string; name: string; phone_number: string; email?: string | null },
): ConsultationDraft {
  return {
    ...draft,
    patient_id: patient.id,
    name: patient.name,
    phone_number: patient.phone_number,
    email: patient.email ?? "",
  };
}

export function clearLinkedPatient(draft: ConsultationDraft): ConsultationDraft {
  return { ...draft, patient_id: "" };
}

export function validateDraft(draft: ConsultationDraft): string {
  if (!draft.patient_id && !draft.name.trim()) return "Enter the person's name.";
  if (!draft.patient_id && !draft.phone_number.trim()) return "Enter a phone number.";
  if (draft.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(draft.email.trim())) {
    return "Enter a valid email address.";
  }
  if (draft.service && !SERVICE_VALUES.has(draft.service)) return "Choose a consultation type.";
  if (!draft.concern.trim()) return "Describe the concern or requested service.";
  if (!SOURCE_VALUES.has(draft.source)) return "Choose where this request was recorded.";
  return "";
}

export function createPayload(draft: ConsultationDraft) {
  return {
    patient_id: draft.patient_id || null,
    name: draft.name.trim() || null,
    phone_number: draft.phone_number.trim() || null,
    email: draft.email.trim() || null,
    service: draft.service || null,
    concern: draft.concern.trim(),
    preferred_timing: draft.preferred_timing.trim(),
    source: draft.source,
    notes: draft.notes.trim(),
  };
}

export function statusChangeBody(status: string): { status: ConsultationStatus } {
  if (!STATUS_VALUES.has(status)) {
    throw new Error("Choose a valid request status.");
  }
  return { status: status as ConsultationStatus };
}
