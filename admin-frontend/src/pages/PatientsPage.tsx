import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { LoadingRow, PageHeader } from "../components/Layout";
import { PatientFiltersPopover } from "../components/PatientFiltersPopover";
import { useAuth } from "../hooks/useAuth";
import { can, isDoctor } from "../lib/access";
import {
  createPatientPayload,
  DUPLICATE_PATIENT_MESSAGE,
  EMPTY_CREATE_FORM,
  patientDisplayName,
  validateCreatePatient,
  type CreatePatientErrors,
  type CreatePatientForm,
} from "../lib/patientCreate";
import {
  activeChips,
  apiParams,
  EMPTY_FILTERS,
  filtersFromParams,
  filtersToParams,
  genderLabel,
  pageFromParams,
  pageRange,
  type PatientFilters,
} from "../lib/patientFilters";
import { GENDER_OPTIONS } from "../lib/patientEdit";
import { api, errorDetail } from "../services/api";
import type { Patient, PatientFilterOptions } from "../types";

const COLUMNS = 5;
const CELL = "px-4 py-3";

export function PatientsPage() {
  const { admin } = useAuth();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => filtersFromParams(params), [params]);
  const search = params.get("search") ?? "";
  const page = pageFromParams(params);
  const [searchDraft, setSearchDraft] = useState(search);
  const [items, setItems] = useState<Patient[]>([]);
  const [total, setTotal] = useState(0);
  const [options, setOptions] = useState<PatientFilterOptions | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);
  const requestId = useRef(0);
  const query = apiParams(filters, search, page).toString();

  useEffect(() => {
    setSearchDraft(search);
  }, [search]);

  useEffect(() => {
    const id = ++requestId.current;
    setLoading(true);
    setError("");
    api<{ items: Patient[]; total: number }>(`/api/patients?${query}`)
      .then((result) => {
        if (id !== requestId.current) return;
        setItems(result.items);
        setTotal(result.total);
      })
      .catch((err: Error) => {
        if (id === requestId.current) setError(err.message);
      })
      .finally(() => {
        if (id === requestId.current) setLoading(false);
      });
  }, [query, reload]);

  useEffect(() => {
    api<PatientFilterOptions>("/api/patients/filter-options").then(setOptions).catch(() => setOptions(null));
  }, [reload]);

  function go(nextFilters: PatientFilters, nextSearch: string, nextPage = 1) {
    setParams(filtersToParams(nextFilters, nextSearch, nextPage));
  }

  const chips = activeChips(filters);
  const range = pageRange(page, total);
  const here = `${location.pathname}${location.search}`;

  return (
    <div>
      <PageHeader
        title="Patients"
        action={
          <div className="flex gap-2">
            {isDoctor(admin) && <Link className="secondary" to="/patients/import">Import patients</Link>}
            {can(admin, "patients.create") && (
              <button className="primary" onClick={() => { setNotice(""); setOpen(true); }} type="button">Add patient</button>
            )}
          </div>
        }
      />
      {notice && <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">{notice}</p>}
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="mb-3 flex flex-wrap items-start gap-3">
        <form
          className="flex min-w-[16rem] flex-1 gap-2"
          role="search"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            go(filters, searchDraft);
          }}
        >
          <input
            aria-label="Search name or phone"
            className={search ? "is-set" : ""}
            placeholder="Search name or phone"
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
          />
          <button className="secondary" type="submit">Search</button>
        </form>
        <PatientFiltersPopover applied={filters} options={options} onApply={(next) => go(next, search)} />
      </div>
      {chips.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2" aria-label="Active filters">
          {chips.map((chip) => (
            <span key={chip.key} className="inline-flex items-center gap-1 rounded-full border border-tide/40 bg-white px-3 py-1 text-sm text-tide">
              {chip.label}
              <button
                type="button"
                className="rounded-full px-1 text-tide hover:bg-tide/10"
                aria-label={`Remove filter ${chip.label}`}
                onClick={() => go({ ...filters, ...chip.clear }, search)}
              >
                ×
              </button>
            </span>
          ))}
          <button type="button" className="text-sm underline" onClick={() => go(filtersFromParams(new URLSearchParams()), search)}>
            Clear all
          </button>
        </div>
      )}
      <p className="mb-2 text-sm text-ink/60" role="status" aria-live="polite">
        {loading
          ? "Loading patients…"
          : total === 0
            ? "No patients match."
            : `Showing ${range.first.toLocaleString()}–${range.last.toLocaleString()} of ${total.toLocaleString()} patients`}
      </p>
      <div className={`panel overflow-x-auto ${loading && items.length > 0 ? "opacity-70" : ""}`}>
        <table className="w-full table-fixed text-left text-sm">
          <colgroup>
            <col className="w-[28%]" />
            <col className="w-[24%]" />
            <col className="w-[12%]" />
            <col className="w-[18%]" />
            <col className="w-[18%]" />
          </colgroup>
          <thead className="text-ink/60">
            <tr>
              <th className={CELL}>Name</th>
              <th className={CELL}>Phone</th>
              <th className={CELL}>Age</th>
              <th className={CELL}>Gender</th>
              <th className={CELL}>WhatsApp opt-in</th>
            </tr>
          </thead>
          <tbody>
            {loading && items.length === 0 && <LoadingRow cols={COLUMNS} label="Loading patients…" />}
            {items.map((patient) => (
              <tr key={patient.id} className="border-t border-line">
                <td className={`${CELL} break-words`}>
                  <Link className="underline" to={`/patients/${patient.id}`} state={{ from: here }}>{patient.name}</Link>
                </td>
                <td className={`${CELL} whitespace-nowrap`}>{patient.phone_number}</td>
                <td className={CELL}>{patient.age ?? <span className="text-ink/50" title="Age not recorded">—</span>}</td>
                <td className={CELL}>{genderLabel(patient.gender) ?? <span className="text-ink/50" title="Gender not recorded">—</span>}</td>
                <td className={CELL}>{patient.whatsapp_opt_in ? "Yes" : "No"}</td>
              </tr>
            ))}
            {!loading && items.length === 0 && <tr><td className="px-4 py-6 text-ink/60" colSpan={COLUMNS}>No patients match.</td></tr>}
          </tbody>
        </table>
      </div>
      {range.pages > 1 && (
        <nav className="mt-3 flex items-center justify-end gap-2 text-sm" aria-label="Patient pages">
          <button className="secondary" type="button" disabled={page <= 1 || loading} onClick={() => go(filters, search, page - 1)}>
            Previous
          </button>
          <span>Page {page.toLocaleString()} of {range.pages.toLocaleString()}</span>
          <button className="secondary" type="button" disabled={page >= range.pages || loading} onClick={() => go(filters, search, page + 1)}>
            Next
          </button>
        </nav>
      )}
      {open && (
        <CreatePatient
          onClose={() => setOpen(false)}
          onCreated={(patient) => {
            setOpen(false);
            setNotice(`${patient.name} was added.`);
            setSearchDraft(patient.phone_number);
            setParams(filtersToParams(EMPTY_FILTERS, patient.phone_number, 1));
            setReload((value) => value + 1);
          }}
        />
      )}
    </div>
  );
}

const CONSENT_SOURCES = [
  "In clinic",
  "Website",
  "WhatsApp",
  "Phone",
  "Other",
] as const;

type SharedPhone = { patients_on_phone: number; has_whatsapp_contact: boolean; message: string };
type ExistingPatient = { id: string; name: string };

export function DuplicatePatientNotice({ patientId }: { patientId: string }) {
  return (
    <div className="rounded-xl border border-clay/30 bg-clay/10 px-3 py-2" role="alert">
      <p>{DUPLICATE_PATIENT_MESSAGE}</p>
      <Link className="mt-2 inline-block font-medium underline" to={`/patients/${patientId}`}>
        Open existing patient profile
      </Link>
    </div>
  );
}

export function CreatePatient({ onClose, onCreated }: { onClose: () => void; onCreated: (patient: Patient) => void }) {
  const [form, setForm] = useState<CreatePatientForm>(EMPTY_CREATE_FORM);
  const [errors, setErrors] = useState<CreatePatientErrors>({});
  const [error, setError] = useState("");
  const [sharedPhone, setSharedPhone] = useState<SharedPhone | null>(null);
  const [duplicate, setDuplicate] = useState<ExistingPatient | null>(null);
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);

  function set<K extends keyof CreatePatientForm>(key: K, value: CreatePatientForm[K]) {
    const resetsShare = key === "phone" || key === "givenName" || key === "surname";
    if (resetsShare) {
      setSharedPhone(null);
      setDuplicate(null);
    }
    setForm((current) => ({
      ...current,
      [key]: value,
      ...(resetsShare ? { confirmSharedPhone: false } : {}),
    }));
    if (key === "givenName" || key === "surname" || key === "phone" || key === "age" || key === "email" || key === "address" || key === "city" || key === "optIn" || key === "consentSource") {
      setErrors((current) => ({ ...current, [key]: undefined, ...(key === "optIn" && value !== "yes" ? { consentSource: undefined } : {}) }));
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    const found = validateCreatePatient(form);
    setErrors(found);
    setError("");
    if (Object.keys(found).length > 0) return;
    if (sharedPhone && !form.confirmSharedPhone) {
      setError("Confirm that this patient shares the phone number, or enter a different number.");
      return;
    }
    lock.current = true;
    setSaving(true);
    try {
      const lookup = await api<{ patient_id: string | null; name: string | null }>(
        `/api/patients/lookup?phone_number=${encodeURIComponent(form.phone.trim())}&name=${encodeURIComponent(patientDisplayName(form))}`,
      );
      if (lookup.patient_id) {
        setDuplicate({ id: lookup.patient_id, name: lookup.name ?? patientDisplayName(form) });
        setError("");
        return;
      }
      const saved = await api<Patient>("/api/patients", {
        method: "POST",
        body: JSON.stringify(createPatientPayload(form)),
      });
      setForm(EMPTY_CREATE_FORM);
      onCreated(saved);
    } catch (err) {
      const detail = errorDetail(err, "The patient could not be saved.");
      if (detail.code === "duplicate_patient" && typeof detail.patient_id === "string") {
        setDuplicate({ id: detail.patient_id, name: patientDisplayName(form) });
        setError("");
      } else if (detail.code === "shared_phone") {
        setSharedPhone({
          patients_on_phone: Number(detail.patients_on_phone ?? 0),
          has_whatsapp_contact: Boolean(detail.has_whatsapp_contact),
          message: detail.message,
        });
        setError("");
      } else {
        setError(detail.message);
      }
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }

  const field = (key: keyof CreatePatientErrors) => ({
    "aria-invalid": Boolean(errors[key]),
    "aria-describedby": errors[key] ? `add-${key}-error` : undefined,
  });
  const fieldError = (key: keyof CreatePatientErrors) =>
    errors[key] ? <p id={`add-${key}-error`} className="mt-1 text-xs text-clay">{errors[key]}</p> : null;

  return (
    <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4" onClick={() => !saving && onClose()}>
      <form
        className="panel max-h-[90vh] w-full max-w-lg space-y-4 overflow-auto p-6 text-sm"
        noValidate
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-patient-title"
        onClick={(event) => event.stopPropagation()}
        onSubmit={onSubmit}
      >
        <h2 id="add-patient-title" className="font-display text-3xl">Add patient</h2>
        <p className="text-ink/70">Fields marked * are required. Age is stored as entered and is not turned into a date of birth.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="font-medium">Given name *</span>
            <input className="mt-1" value={form.givenName} maxLength={120} autoComplete="given-name" onChange={(event) => set("givenName", event.target.value)} {...field("givenName")} />
            {fieldError("givenName")}
          </label>
          <label className="block">
            <span className="font-medium">Surname (optional)</span>
            <input className="mt-1" value={form.surname} maxLength={120} autoComplete="family-name" onChange={(event) => set("surname", event.target.value)} {...field("surname")} />
            {fieldError("surname")}
          </label>
        </div>
        <label className="block">
          <span className="font-medium">Phone number *</span>
          <input className="mt-1" inputMode="tel" value={form.phone} autoComplete="tel" onChange={(event) => set("phone", event.target.value)} {...field("phone")} />
          {fieldError("phone")}
        </label>
        {duplicate && <DuplicatePatientNotice patientId={duplicate.id} />}
        {sharedPhone && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
            <p>{sharedPhone.message}</p>
            <p className="mt-1">This does not merge the two records. The existing WhatsApp contact for this number stays the contact.</p>
            <label className="mt-2 flex items-start gap-2">
              <input
                className="mt-0.5 w-auto"
                type="checkbox"
                checked={form.confirmSharedPhone}
                onChange={(event) => set("confirmSharedPhone", event.target.checked)}
              />
              <span>This is a different person who shares this number with {sharedPhone.patients_on_phone} other patient{sharedPhone.patients_on_phone === 1 ? "" : "s"}.</span>
            </label>
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="font-medium">Age (optional)</span>
            <input className="mt-1" inputMode="numeric" value={form.age} onChange={(event) => set("age", event.target.value)} {...field("age")} />
            {fieldError("age")}
            <span className="mt-1 block text-xs text-ink/60">Years, as of today.</span>
          </label>
          <label className="block">
            <span className="font-medium">Gender (optional)</span>
            <select className={`mt-1 ${form.gender ? "is-set" : ""}`} value={form.gender} onChange={(event) => set("gender", event.target.value)}>
              <option value="">Not recorded</option>
              {GENDER_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
        </div>
        <label className="block">
          <span className="font-medium">Full address (optional)</span>
          <textarea className="mt-1" rows={2} value={form.address} maxLength={1000} onChange={(event) => set("address", event.target.value)} {...field("address")} />
          {fieldError("address")}
        </label>
        <label className="block">
          <span className="font-medium">City (optional)</span>
          <input className="mt-1" value={form.city} maxLength={120} onChange={(event) => set("city", event.target.value)} {...field("city")} />
          {fieldError("city")}
        </label>
        <label className="block">
          <span className="font-medium">Email (optional)</span>
          <input className="mt-1" type="email" value={form.email} maxLength={255} onChange={(event) => set("email", event.target.value)} {...field("email")} />
          {fieldError("email")}
        </label>
        <fieldset className="space-y-2 rounded-xl border border-line bg-paper px-3 py-3">
          <legend className="px-1 font-medium">WhatsApp consent *</legend>
          <p className="text-ink/70">Record consent only when the patient has agreed. Choosing No does not opt them out and does not send a message.</p>
          <label className="flex items-start gap-2">
            <input className="mt-0.5 w-auto" type="radio" name="whatsapp-consent" checked={form.optIn === "yes"} onChange={() => set("optIn", "yes")} />
            <span>Yes — the patient has agreed to WhatsApp messages</span>
          </label>
          <label className="flex items-start gap-2">
            <input className="mt-0.5 w-auto" type="radio" name="whatsapp-consent" checked={form.optIn === "no"} onChange={() => set("optIn", "no")} />
            <span>No — consent has not been given</span>
          </label>
          {fieldError("optIn")}
          {form.optIn === "yes" && (
            <div>
              <label className="mt-2 block font-medium" htmlFor="consent-source">Where was consent collected? *</label>
              <select
                id="consent-source"
                className={`mt-1 ${form.consentSource ? "is-set" : ""}`}
                value={form.consentSource}
                onChange={(event) => set("consentSource", event.target.value)}
                {...field("consentSource")}
              >
                <option value="">Select a source</option>
                {CONSENT_SOURCES.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
              {fieldError("consentSource")}
            </div>
          )}
        </fieldset>
        {error && <p className="text-sm text-clay" role="alert">{error}</p>}
        <div className="flex gap-2">
          <button className="primary" type="submit" disabled={saving} aria-busy={saving}>{saving ? "Saving…" : "Save patient"}</button>
          <button className="secondary" type="button" onClick={onClose} disabled={saving}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
