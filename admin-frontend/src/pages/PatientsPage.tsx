import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { LoadingRow, PageHeader, StatusBadge, when } from "../components/Layout";
import { PatientFiltersPopover } from "../components/PatientFiltersPopover";
import { useAuth } from "../hooks/useAuth";
import {
  activeChips,
  apiParams,
  filtersFromParams,
  filtersToParams,
  genderLabel,
  pageFromParams,
  pageRange,
  type PatientFilters,
} from "../lib/patientFilters";
import { api } from "../services/api";
import { AUDIENCES, type Patient, type PatientFilterOptions } from "../types";

const COLUMNS = 8;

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
            {admin?.role === "admin" && <Link className="secondary" to="/patients/import">Import patients</Link>}
            <button className="primary" onClick={() => setOpen(true)} type="button">Add patient</button>
          </div>
        }
      />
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
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th>Phone</th>
              <th>Age</th>
              <th>Gender</th>
              <th>WhatsApp opt-in</th>
              <th>Segment</th>
              <th>Last interaction</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading && items.length === 0 && <LoadingRow cols={COLUMNS} label="Loading patients…" />}
            {items.map((patient) => (
              <tr key={patient.id} className="border-t border-line">
                <td className="px-4 py-3">
                  <Link className="underline" to={`/patients/${patient.id}`} state={{ from: here }}>{patient.name}</Link>
                </td>
                <td>{patient.phone_number}</td>
                <td>{patient.age ?? <span className="text-ink/50" title="Age not recorded">—</span>}</td>
                <td>{genderLabel(patient.gender) ?? <span className="text-ink/50" title="Gender not recorded">—</span>}</td>
                <td>{patient.whatsapp_opt_in ? "Yes" : "No"}</td>
                <td>{patient.segments.join(", ") || "—"}</td>
                <td>{when(patient.last_interaction_at)}</td>
                <td><StatusBadge value={patient.status} /></td>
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
      {open && <CreatePatient onClose={() => { setOpen(false); setReload((value) => value + 1); }} />}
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

function CreatePatient({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [source, setSource] = useState("");
  const [segments, setSegments] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [nameError, setNameError] = useState("");
  const [phoneError, setPhoneError] = useState("");
  const [sourceError, setSourceError] = useState("");
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    const nextName = name.trim() ? "" : "Enter the patient's name.";
    const nextPhone = phone.trim() ? "" : "Enter a phone number.";
    const nextSource = source.trim() ? "" : "Select where WhatsApp consent was collected.";
    setNameError(nextName);
    setPhoneError(nextPhone);
    setSourceError(nextSource);
    if (nextName || nextPhone || nextSource) return;
    lock.current = true;
    setSaving(true);
    setError("");
    try {
      await api("/api/patients", {
        method: "POST",
        body: JSON.stringify({
          name,
          phone_number: phone,
          email: email || null,
          opt_in: true,
          consent_source: source,
          segment_slugs: segments,
        }),
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save patient");
      lock.current = false;
      setSaving(false);
    }
  }

  function toggle(slug: string) {
    setSegments((current) => (current.includes(slug) ? current.filter((item) => item !== slug) : [...current, slug]));
  }

  return (
    <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4">
      <form className="panel max-h-[90vh] w-full max-w-lg space-y-3 overflow-auto p-6" noValidate onSubmit={onSubmit}>
        <h2 className="font-display text-3xl">Add patient</h2>
        <div className="rounded-xl border border-line bg-paper px-3 py-2 text-sm text-ink/80">
          <p>WhatsApp consent is required to add a patient.</p>
          <p>Add only patients who have already agreed to receive WhatsApp messages.</p>
        </div>
        <div>
          <input placeholder="Name" value={name} aria-invalid={Boolean(nameError)} onChange={(event) => { setName(event.target.value); setNameError(""); }} />
          {nameError && <p className="mt-1 text-xs text-clay">{nameError}</p>}
        </div>
        <div>
          <input placeholder="Phone" value={phone} aria-invalid={Boolean(phoneError)} onChange={(event) => { setPhone(event.target.value); setPhoneError(""); }} />
          {phoneError && <p className="mt-1 text-xs text-clay">{phoneError}</p>}
        </div>
        <input placeholder="Email (optional)" type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
        <div>
          <select
            className={source ? "is-set" : ""}
            value={source}
            aria-invalid={Boolean(sourceError)}
            aria-label="Where was WhatsApp consent collected?"
            onChange={(event) => {
              setSource(event.target.value);
              setSourceError("");
            }}
          >
            <option value="">Where was consent collected?</option>
            {CONSENT_SOURCES.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
          {sourceError && <p className="mt-1 text-xs text-clay">{sourceError}</p>}
        </div>
        <div className="space-y-1 text-sm">
          <p className="text-ink/60">Interests / preferences (optional)</p>
          {AUDIENCES.filter(([value]) => value !== "all_opted_in").map(([value, label]) => (
            <label key={value} className="flex items-center gap-2">
              <input className="w-auto" type="checkbox" checked={segments.includes(value)} onChange={() => toggle(value)} />
              {label}
            </label>
          ))}
        </div>
        {error && <p className="text-sm text-clay" role="alert">{error}</p>}
        <div className="flex gap-2">
          <button className="primary" type="submit" disabled={saving} aria-busy={saving}>{saving ? "Saving…" : "Save"}</button>
          <button className="secondary" type="button" onClick={onClose} disabled={saving}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
