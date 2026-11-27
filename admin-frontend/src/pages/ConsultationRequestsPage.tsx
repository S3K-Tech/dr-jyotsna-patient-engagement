import { FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingRow, PageHeader } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import {
  applyLinkedPatient,
  clearLinkedPatient,
  CONSULTATION_SOURCES,
  CONSULTATION_STATUSES,
  consultationListParams,
  consultationSourceLabel,
  consultationStatusLabel,
  createPayload,
  EMPTY_DRAFT,
  validateDraft,
  type ConsultationDraft,
  type ConsultationRequest,
  type RequestListFilter,
} from "../lib/consultationRequest";
import { api, friendlyError } from "../services/api";
import { APPOINTMENT_TYPES, type Patient } from "../types";

const FILTERS = [["all", "All"], ...CONSULTATION_STATUSES, ["closed", "Declined or withdrawn"]] as const;
const PAGE_SIZE = 50;

export function ConsultationStatusBadge({ value }: { value: string }) {
  const tone =
    value === "scheduled"
      ? "bg-emerald-100 text-emerald-900"
      : value === "declined" || value === "withdrawn"
        ? "bg-rose-100 text-rose-900"
        : value === "contacted"
          ? "bg-amber-100 text-amber-950"
          : "bg-stone-200 text-stone-800";
  return (
    <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${tone}`}>{consultationStatusLabel(value)}</span>
  );
}

export function ConsultationRequestsPage() {
  const { admin } = useAuth();
  const [items, setItems] = useState<ConsultationRequest[]>([]);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState<RequestListFilter>("all");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [createdOn, setCreatedOn] = useState("");
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [open, setOpen] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      const next = search.trim();
      setDebouncedSearch((current) => {
        if (current !== next) {
          setLimit(PAGE_SIZE);
          setItems([]);
        }
        return next;
      });
    }, 250);
    return () => window.clearTimeout(handle);
  }, [search]);

  useEffect(() => {
    const id = ++requestId.current;
    setLoading(true);
    setError("");
    const params = consultationListParams({
      filter,
      search: debouncedSearch,
      createdOn,
      limit,
      offset: 0,
    });
    api<{ items: ConsultationRequest[]; total: number }>(`/api/consultation-requests?${params.toString()}`)
      .then((result) => {
        if (id !== requestId.current) return;
        setTotal(result.total);
        setItems(result.items);
      })
      .catch((err: unknown) => {
        if (id === requestId.current) {
          setItems([]);
          setError(friendlyError(err, "Consultation requests could not be loaded. Try again."));
        }
      })
      .finally(() => {
        if (id === requestId.current) setLoading(false);
      });
  }, [filter, debouncedSearch, createdOn, limit, reloadToken]);

  return (
    <div>
      <PageHeader
        title="Consultation requests"
        action={
          can(admin, "consultations.manage") ? (
            <button className="primary" type="button" onClick={() => { setNotice(""); setOpen(true); }}>
              + New request
            </button>
          ) : undefined
        }
      />
      <p className="mb-4 text-sm text-ink/70">
        Enquiries waiting for the clinic. Recording a request does not book a visit.
      </p>
      {notice && (
        <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="mb-4 text-sm text-clay" role="alert">
          {error}{" "}
          <button className="underline" type="button" onClick={() => setReloadToken((value) => value + 1)}>
            Try again
          </button>
        </p>
      )}
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_12rem]">
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-search">Search by name or phone</label>
          <input
            id="request-search"
            value={search}
            placeholder="Name or phone"
            autoComplete="off"
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-created-on">Created on</label>
          <input
            id="request-created-on"
            type="date"
            value={createdOn}
            onChange={(event) => {
              setCreatedOn(event.target.value);
              setLimit(PAGE_SIZE);
              setItems([]);
              setLoading(true);
              setError("");
            }}
          />
        </div>
      </div>
      <div className="mb-5 flex flex-wrap gap-2">
        {FILTERS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={filter === value}
            onClick={() => {
              if (value === filter) return;
              setFilter(value);
              setLimit(PAGE_SIZE);
              setItems([]);
              setLoading(true);
              setError("");
            }}
            className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${
              filter === value ? "border-deep bg-deep text-white" : "border-line bg-white text-ink/80 hover:bg-paper"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="panel overflow-x-auto" aria-busy={loading}>
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Phone</th>
              <th className="px-4 py-3">Concern</th>
              <th className="px-4 py-3">Preferred timing</th>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody>
            {loading && items.length === 0 && <LoadingRow cols={6} label="Loading consultation requests…" />}
            {items.map((item) => (
              <tr key={item.id} className="border-t border-line">
                <td className="px-4 py-3">
                  <Link className="underline" to={`/appointments/requests/${item.id}`}>
                    {item.name}
                  </Link>
                </td>
                <td className="px-4 py-3 whitespace-nowrap">{item.phone_number}</td>
                <td className="px-4 py-3 max-w-xs truncate">{item.concern}</td>
                <td className="px-4 py-3">{item.preferred_timing || "—"}</td>
                <td className="px-4 py-3">{consultationSourceLabel(item.source)}</td>
                <td className="px-4 py-3">
                  <ConsultationStatusBadge value={item.status} />
                </td>
              </tr>
            ))}
            {!loading && !error && items.length === 0 && (
              <tr>
                <td className="px-4 py-6 text-ink/60" colSpan={6}>
                  No consultation requests in this view.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {total > 0 && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm text-ink/70">
          <p>Showing {items.length} of {total}</p>
          {items.length < total && limit < 200 && (
            <button
              className="secondary"
              type="button"
              disabled={loading}
              onClick={() => setLimit((current) => Math.min(current + PAGE_SIZE, 200))}
            >
              {loading ? "Loading…" : "Load more"}
            </button>
          )}
        </div>
      )}
      {open && (
        <RequestForm
          onClose={() => setOpen(false)}
          onCreated={() => {
            setOpen(false);
            setNotice("Consultation request recorded.");
            setFilter("all");
            setSearch("");
            setDebouncedSearch("");
            setCreatedOn("");
            setLimit(PAGE_SIZE);
            setReloadToken((value) => value + 1);
          }}
        />
      )}
    </div>
  );
}

export function RequestForm({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [draft, setDraft] = useState<ConsultationDraft>(EMPTY_DRAFT);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Patient[]>([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);

  useEffect(() => {
    if (draft.patient_id) return;
    const handle = window.setTimeout(() => {
      const params = new URLSearchParams({ limit: "8" });
      if (query.trim()) params.set("search", query.trim());
      api<{ items: Patient[] }>(`/api/patients?${params.toString()}`)
        .then((result) => setResults(result.items))
        .catch(() => setResults([]));
    }, 250);
    return () => window.clearTimeout(handle);
  }, [query, draft.patient_id]);

  function update<K extends keyof ConsultationDraft>(key: K, value: ConsultationDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    setError("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const problem = validateDraft(draft);
    if (problem) {
      setError(problem);
      return;
    }
    if (lock.current) return;
    lock.current = true;
    setSaving(true);
    try {
      await api<ConsultationRequest>("/api/consultation-requests", {
        method: "POST",
        body: JSON.stringify(createPayload(draft)),
      });
      onCreated();
    } catch (err) {
      setError(friendlyError(err, "The request could not be saved. Please try again."));
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }

  return (
    <form className="panel mt-6 space-y-3 p-5" onSubmit={submit}>
      <h2 className="font-display text-2xl">New consultation request</h2>
      <div>
        <label className="mb-1 block text-sm text-ink/70" htmlFor="request-patient-search">
          Link an existing patient (optional)
        </label>
        {draft.patient_id ? (
          <p className="text-sm">
            Linked to {draft.name} · {draft.phone_number}{" "}
            <button className="underline" type="button" onClick={() => setDraft((current) => clearLinkedPatient(current))}>
              Remove link
            </button>
          </p>
        ) : (
          <>
            <input
              id="request-patient-search"
              placeholder="Search patients by name or phone"
              value={query}
              autoComplete="off"
              onChange={(event) => setQuery(event.target.value)}
            />
            {results.length > 0 && (
              <div className="mt-2 max-h-36 overflow-auto rounded-xl border border-line">
                {results.map((patient) => (
                  <button
                    key={patient.id}
                    type="button"
                    className="block w-full border-t border-line px-3 py-2 text-left text-sm first:border-t-0 hover:bg-paper"
                    onClick={() => setDraft((current) => applyLinkedPatient(current, patient))}
                  >
                    {patient.name} · {patient.phone_number}
                  </button>
                ))}
              </div>
            )}
          </>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-name">Name</label>
          <input id="request-name" value={draft.name} onChange={(event) => update("name", event.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-phone">Phone</label>
          <input id="request-phone" value={draft.phone_number} onChange={(event) => update("phone_number", event.target.value)} />
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-email">Email (optional)</label>
          <input id="request-email" type="email" value={draft.email} onChange={(event) => update("email", event.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-service">Requested service</label>
          <select id="request-service" value={draft.service} onChange={(event) => update("service", event.target.value)}>
            <option value="">Not specified</option>
            {APPOINTMENT_TYPES.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </div>
      </div>
      <div>
        <label className="mb-1 block text-sm text-ink/70" htmlFor="request-concern">Concern</label>
        <textarea id="request-concern" rows={3} value={draft.concern} onChange={(event) => update("concern", event.target.value)} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-timing">Preferred timing</label>
          <input id="request-timing" value={draft.preferred_timing} onChange={(event) => update("preferred_timing", event.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-source">Source</label>
          <select
            id="request-source"
            value={draft.source}
            onChange={(event) => update("source", event.target.value as ConsultationDraft["source"])}
          >
            {CONSULTATION_SOURCES.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </div>
      </div>
      <div>
        <label className="mb-1 block text-sm text-ink/70" htmlFor="request-notes">Staff notes</label>
        <textarea id="request-notes" rows={2} value={draft.notes} onChange={(event) => update("notes", event.target.value)} />
      </div>
      {error && <p className="text-sm text-clay" role="alert">{error}</p>}
      <div className="flex gap-2">
        <button className="primary" type="submit" disabled={saving} aria-busy={saving}>
          {saving ? "Saving…" : "Save request"}
        </button>
        <button className="secondary" type="button" onClick={onClose} disabled={saving}>Close</button>
      </div>
    </form>
  );
}
