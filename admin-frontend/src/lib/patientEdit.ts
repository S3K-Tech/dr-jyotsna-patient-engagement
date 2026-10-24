import type { Patient } from "../types";
import { MAX_AGE } from "./patientFilters";

/** Editable profile fields. WhatsApp consent is deliberately absent: it has its own workflow. */
export type PatientForm = {
  name: string;
  phone_number: string;
  email: string;
  age: string;
  date_of_birth: string;
  gender: string;
  address: string;
  city: string;
  status: string;
  segment_slugs: string[];
};

export type PatientFormErrors = Partial<Record<keyof PatientForm, string>>;

export const GENDER_OPTIONS = [
  ["female", "Female"],
  ["male", "Male"],
  ["transgender", "Transgender"],
  ["other", "Other"],
] as const;

export function formFromPatient(patient: Patient): PatientForm {
  return {
    name: patient.name,
    phone_number: patient.phone_number,
    email: patient.email ?? "",
    age: patient.age === null || patient.age === undefined ? "" : String(patient.age),
    date_of_birth: patient.date_of_birth ?? "",
    gender: patient.gender ?? "",
    address: patient.address ?? "",
    city: patient.city ?? "",
    status: patient.status,
    segment_slugs: [...patient.segments].sort(),
  };
}

function todayIso(now: Date): string {
  return now.toISOString().slice(0, 10);
}

export function validatePatientForm(form: PatientForm, now: Date = new Date()): PatientFormErrors {
  const errors: PatientFormErrors = {};
  if (!form.name.trim()) errors.name = "Name is required.";
  const phone = form.phone_number.trim();
  if (!phone) errors.phone_number = "Phone number is required.";
  else if (!/^\+?[\d\s\-()]{8,20}$/.test(phone)) errors.phone_number = "Enter a phone number using digits, with an optional leading +.";
  const email = form.email.trim();
  if (email && !/^[^\s@]+@[^\s@]+$/.test(email)) errors.email = "Enter a valid email address.";
  const age = form.age.trim();
  if (age && (!/^\d{1,3}$/.test(age) || Number(age) > MAX_AGE)) errors.age = `Age must be a whole number from 0 to ${MAX_AGE}.`;
  if (form.date_of_birth) {
    const today = todayIso(now);
    const earliest = `${now.getUTCFullYear() - MAX_AGE}-01-01`;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(form.date_of_birth)) errors.date_of_birth = "Enter a valid date.";
    else if (form.date_of_birth > today) errors.date_of_birth = "Date of birth cannot be in the future.";
    else if (form.date_of_birth < earliest) errors.date_of_birth = `Date of birth cannot be more than ${MAX_AGE} years ago.`;
  }
  if (form.status !== "active" && form.status !== "inactive") errors.status = "Choose active or inactive.";
  return errors;
}

/** Only fields that differ from the saved patient. Empty optional fields are sent as null to clear them. */
export function changedFields(patient: Patient, form: PatientForm): Record<string, unknown> {
  const saved = formFromPatient(patient);
  const changes: Record<string, unknown> = {};
  if (form.name.trim() !== saved.name) changes.name = form.name.trim();
  if (form.phone_number.trim() !== saved.phone_number) changes.phone_number = form.phone_number.trim();
  for (const key of ["email", "gender", "address", "city", "date_of_birth"] as const) {
    const next = form[key].trim();
    if (next !== saved[key]) changes[key] = next || null;
  }
  if (form.age.trim() !== saved.age) changes.age = form.age.trim() ? Number(form.age.trim()) : null;
  if (form.status !== saved.status) changes.status = form.status;
  const segments = [...form.segment_slugs].sort();
  if (segments.join(",") !== saved.segment_slugs.join(",")) changes.segment_slugs = segments;
  return changes;
}
