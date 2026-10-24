import { useRef, useState } from "react";
import { changedFields, formFromPatient, GENDER_OPTIONS, validatePatientForm, type PatientForm, type PatientFormErrors } from "../lib/patientEdit";
import { api, errorDetail } from "../services/api";
import { AUDIENCES, type Patient } from "../types";

type SharedPhone = { patients_on_phone: number; has_whatsapp_contact: boolean; message: string };

export function PatientEditPanel({
  patient,
  onClose,
  onSaved,
}: {
  patient: Patient;
  onClose: () => void;
  onSaved: (patient: Patient) => void;
}) {
  const [form, setForm] = useState<PatientForm>(() => formFromPatient(patient));
  const [errors, setErrors] = useState<PatientFormErrors>({});
  const [formError, setFormError] = useState("");
  const [sharedPhone, setSharedPhone] = useState<SharedPhone | null>(null);
  const [confirmShared, setConfirmShared] = useState(false);
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);

  const changes = changedFields(patient, form);
  const phoneChanged = "phone_number" in changes;
  const dirty = Object.keys(changes).length > 0;

  function set<K extends keyof PatientForm>(key: K, value: PatientForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
    if (key === "phone_number") {
      setSharedPhone(null);
      setConfirmShared(false);
    }
  }

  function toggleSegment(slug: string) {
    const next = form.segment_slugs.includes(slug)
      ? form.segment_slugs.filter((item) => item !== slug)
      : [...form.segment_slugs, slug];
    set("segment_slugs", next);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    const found = validatePatientForm(form);
    setErrors(found);
    setFormError("");
    if (Object.keys(found).length > 0) return;
    if (!dirty) {
      onClose();
      return;
    }
    if (sharedPhone && !confirmShared) {
      setFormError("Confirm that this patient shares the phone number, or change it.");
      return;
    }
    lock.current = true;
    setSaving(true);
    try {
      const saved = await api<Patient>(`/api/patients/${patient.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          ...changes,
          confirm_shared_phone: confirmShared,
          expected_updated_at: patient.updated_at,
        }),
      });
      onSaved(saved);
    } catch (err) {
      const detail = errorDetail(err, "The patient could not be saved.");
      if (detail.code === "shared_phone") {
        setSharedPhone({
          patients_on_phone: Number(detail.patients_on_phone ?? 0),
          has_whatsapp_contact: Boolean(detail.has_whatsapp_contact),
          message: detail.message,
        });
      } else {
        setFormError(detail.message);
      }
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }

  const field = (key: keyof PatientForm) => ({
    "aria-invalid": Boolean(errors[key]),
    "aria-describedby": errors[key] ? `edit-${key}-error` : undefined,
  });
  const fieldError = (key: keyof PatientForm) =>
    errors[key] ? <p id={`edit-${key}-error`} className="mt-1 text-xs text-clay">{errors[key]}</p> : null;

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink/30" onClick={() => !saving && onClose()}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="edit-patient-title"
        className="h-full w-full max-w-lg overflow-y-auto bg-white p-6 shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="mb-5 flex items-start justify-between gap-3">
          <h2 id="edit-patient-title" className="font-display text-2xl">Edit patient</h2>
          <button className="secondary" type="button" onClick={onClose} disabled={saving}>Cancel</button>
        </div>
        <form className="space-y-4 text-sm" noValidate onSubmit={save}>
          <label className="block">
            <span className="font-medium">Name</span>
            <input className="mt-1" value={form.name} maxLength={255} onChange={(e) => set("name", e.target.value)} {...field("name")} />
            {fieldError("name")}
          </label>
          <label className="block">
            <span className="font-medium">Phone number</span>
            <input className="mt-1" inputMode="tel" value={form.phone_number} onChange={(e) => set("phone_number", e.target.value)} {...field("phone_number")} />
            {fieldError("phone_number")}
          </label>
          {phoneChanged && patient.send_eligibility?.consent_state === "opted_in" && (
            <p className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
              WhatsApp consent stays with this patient record and is not changed by this edit. If the patient only consented for the old number, record an opt-out and collect consent for the new number in the WhatsApp consent section.
            </p>
          )}
          {sharedPhone && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
              <p>{sharedPhone.message}</p>
              <label className="mt-2 flex items-start gap-2">
                <input className="mt-0.5 w-auto" type="checkbox" checked={confirmShared} onChange={(e) => setConfirmShared(e.target.checked)} />
                <span>This patient shares this number with {sharedPhone.patients_on_phone} other patient{sharedPhone.patients_on_phone === 1 ? "" : "s"} (for example a family member).</span>
              </label>
            </div>
          )}
          <label className="block">
            <span className="font-medium">Email</span>
            <input className="mt-1" type="email" value={form.email} maxLength={255} onChange={(e) => set("email", e.target.value)} {...field("email")} />
            {fieldError("email")}
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              <span className="font-medium">Age (years)</span>
              <input className="mt-1" inputMode="numeric" value={form.age} onChange={(e) => set("age", e.target.value)} {...field("age")} />
              {fieldError("age")}
              <span className="mt-1 block text-xs text-ink/60">Recorded as of today. Not used to work out a date of birth.</span>
            </label>
            <label className="block">
              <span className="font-medium">Date of birth</span>
              <input className="mt-1" type="date" value={form.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} {...field("date_of_birth")} />
              {fieldError("date_of_birth")}
              <span className="mt-1 block text-xs text-ink/60">Leave blank unless the exact date is known.</span>
            </label>
          </div>
          <label className="block">
            <span className="font-medium">Gender</span>
            <select className="mt-1" value={form.gender} onChange={(e) => set("gender", e.target.value)}>
              <option value="">Not recorded</option>
              {GENDER_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="font-medium">Address</span>
            <textarea className="mt-1" rows={2} value={form.address} maxLength={1000} onChange={(e) => set("address", e.target.value)} />
          </label>
          <label className="block">
            <span className="font-medium">City</span>
            <input className="mt-1" value={form.city} maxLength={120} onChange={(e) => set("city", e.target.value)} />
          </label>
          <label className="block">
            <span className="font-medium">Patient status</span>
            <select className="mt-1" value={form.status} onChange={(e) => set("status", e.target.value)} {...field("status")}>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
            <span className="mt-1 block text-xs text-ink/60">Inactive patients receive no campaigns or appointment reminders.</span>
          </label>
          <fieldset>
            <legend className="font-medium">Preferences</legend>
            <div className="mt-1 flex flex-wrap gap-3">
              {AUDIENCES.filter(([value]) => value !== "all_opted_in").map(([value, label]) => (
                <label key={value} className="flex items-center gap-2">
                  <input className="w-auto" type="checkbox" checked={form.segment_slugs.includes(value)} onChange={() => toggleSegment(value)} />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          <p className="rounded-xl border border-line bg-paper px-3 py-2 text-ink/70">
            WhatsApp consent and opt-outs are not edited here. Use the WhatsApp consent section so every change is recorded with its source.
          </p>
          {formError && <p className="text-clay" role="alert">{formError}</p>}
          <div className="flex gap-2">
            <button className="primary" type="submit" disabled={saving || !dirty} aria-busy={saving}>
              {saving ? "Saving…" : "Save changes"}
            </button>
            <button className="secondary" type="button" onClick={onClose} disabled={saving}>Cancel</button>
          </div>
        </form>
      </aside>
    </div>
  );
}
