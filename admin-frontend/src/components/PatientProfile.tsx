import type { ReactNode } from "react";
import { ageText, formatRecordedDate, genderLabel } from "../lib/patientFilters";
import { AUDIENCES, labelFor, type Patient } from "../types";
import { StatusBadge, when } from "./Layout";

const SOURCE_LABELS: Record<string, string> = {
  import: "Imported from a patient file",
  manual: "Added by clinic staff",
  whatsapp: "First contact on WhatsApp",
  household_contact: "Household WhatsApp contact",
};

export function NotRecorded({ label = "Not recorded" }: { label?: string }) {
  return <span className="text-ink/50 italic">{label}</span>;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[9rem_1fr] gap-3 border-t border-line py-2 first:border-t-0">
      <dt className="text-ink/60">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  );
}

function value(text: string | null | undefined, missing?: string) {
  return text ? text : <NotRecorded label={missing} />;
}

export function consentSummary(patient: Patient): string {
  const decision = patient.send_eligibility;
  if (decision) {
    if (decision.consent_state === "opted_in") return "Opted in";
    if (decision.consent_state === "opted_out") {
      return decision.opted_out_on_other_record ? "Opted out (another patient on this phone number)" : "Opted out";
    }
    return "No active opt-in";
  }
  if (patient.whatsapp_opt_in) return "Opted in";
  if (patient.consent?.opted_out_at) return "Opted out";
  return "No active opt-in";
}

export function PatientProfile({ patient }: { patient: Patient }) {
  return (
    <dl className="text-sm">
      <Field label="Name">{patient.name}</Field>
      <Field label="Phone">{patient.phone_number}</Field>
      <Field label="Email">{value(patient.email)}</Field>
      <Field label="Age">{value(ageText(patient))}</Field>
      <Field label="Date of birth">
        {patient.date_of_birth ? formatRecordedDate(patient.date_of_birth) : <NotRecorded />}
      </Field>
      <Field label="Gender">{value(genderLabel(patient.gender))}</Field>
      <Field label="Address">{value(patient.address)}</Field>
      <Field label="City">{value(patient.city)}</Field>
      <Field label="WhatsApp consent">{consentSummary(patient)}</Field>
      <Field label="Patient status"><StatusBadge value={patient.status} /></Field>
      <Field label="Preferences">
        {patient.segments.length ? patient.segments.map((slug) => labelFor(AUDIENCES, slug)).join(", ") : <NotRecorded label="None" />}
      </Field>
      <Field label="Record source">{value(patient.source ? SOURCE_LABELS[patient.source] ?? patient.source : null)}</Field>
      <Field label="Added">{when(patient.created_at)}</Field>
      <Field label="Last interaction">{patient.last_interaction_at ? when(patient.last_interaction_at) : <NotRecorded label="No interactions yet" />}</Field>
    </dl>
  );
}
