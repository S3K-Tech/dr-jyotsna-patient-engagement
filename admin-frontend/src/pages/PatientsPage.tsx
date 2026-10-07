import { FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingRow, PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import { AUDIENCES, type Patient } from "../types";

export function PatientsPage() {
  const [items, setItems] = useState<Patient[]>([]);
  const [search, setSearch] = useState("");
  const [optIn, setOptIn] = useState("");
  const [segment, setSegment] = useState("");
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [filtering, setFiltering] = useState(false);
  const requestId = useRef(0);

  function load(fromFilter = false) {
    const id = ++requestId.current;
    setLoading(true);
    setFiltering(fromFilter);
    setError("");
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (optIn) params.set("opt_in", optIn);
    if (segment) params.set("segment", segment);
    api<{ items: Patient[] }>(`/api/patients?${params.toString()}`)
      .then((result) => {
        if (id === requestId.current) setItems(result.items);
      })
      .catch((err: Error) => {
        if (id === requestId.current) setError(err.message);
      })
      .finally(() => {
        if (id !== requestId.current) return;
        setLoading(false);
        setFiltering(false);
      });
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div>
      <PageHeader title="Patients" action={<button className="primary" onClick={() => setOpen(true)} type="button">Add patient</button>} />
      {error && <p className="mb-4 text-clay">{error}</p>}
      <form
        className="mb-4 grid gap-3 md:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          load(true);
        }}
      >
        <input className={search ? "is-set" : ""} placeholder="Search name or phone" value={search} onChange={(event) => setSearch(event.target.value)} />
        <select className={optIn ? "is-set" : ""} value={optIn} onChange={(event) => setOptIn(event.target.value)}>
          <option value="">Any WhatsApp consent</option>
          <option value="opted_in">Opted in</option>
          <option value="opted_out">Opted out</option>
          <option value="missing">No active opt-in</option>
        </select>
        <select className={segment ? "is-set" : ""} value={segment} onChange={(event) => setSegment(event.target.value)}>
          <option value="">Any preference</option>
          {AUDIENCES.filter(([value]) => value !== "all_opted_in").map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
        <button className="secondary" type="submit" disabled={filtering} aria-busy={filtering}>
          {filtering ? "Filtering…" : "Filter"}
        </button>
      </form>
      {loading && items.length > 0 && (
        <p className="mb-2 text-sm text-ink/60" role="status">{filtering ? "Filtering patients…" : "Loading patients…"}</p>
      )}
      <div className={`panel overflow-x-auto ${loading && items.length > 0 ? "opacity-70" : ""}`}>
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th>Phone</th>
              <th>WhatsApp opt-in</th>
              <th>Segment</th>
              <th>Last interaction</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading && items.length === 0 && <LoadingRow cols={6} label="Loading patients…" />}
            {items.map((patient) => (
              <tr key={patient.id} className="border-t border-line">
                <td className="px-4 py-3"><Link className="underline" to={`/patients/${patient.id}`}>{patient.name}</Link></td>
                <td>{patient.phone_number}</td>
                <td>{patient.whatsapp_opt_in ? "Yes" : "No"}</td>
                <td>{patient.segments.join(", ") || "—"}</td>
                <td>{when(patient.last_interaction_at)}</td>
                <td><StatusBadge value={patient.status} /></td>
              </tr>
            ))}
            {!loading && items.length === 0 && <tr><td className="px-4 py-6 text-ink/60" colSpan={6}>No patients match.</td></tr>}
          </tbody>
        </table>
      </div>
      {open && <CreatePatient onClose={() => { setOpen(false); load(); }} />}
    </div>
  );
}

function CreatePatient({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [optIn, setOptIn] = useState(false);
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
    const nextSource = optIn && !source.trim() ? "Say where this consent was collected." : "";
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
          opt_in: optIn,
          consent_source: optIn ? source : null,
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
        <p className="text-sm text-ink/70">A phone number is not WhatsApp consent. Opt in only when the patient has agreed.</p>
        <div>
          <input placeholder="Name" value={name} aria-invalid={Boolean(nameError)} onChange={(event) => { setName(event.target.value); setNameError(""); }} />
          {nameError && <p className="mt-1 text-xs text-clay">{nameError}</p>}
        </div>
        <div>
          <input placeholder="Phone" value={phone} aria-invalid={Boolean(phoneError)} onChange={(event) => { setPhone(event.target.value); setPhoneError(""); }} />
          {phoneError && <p className="mt-1 text-xs text-clay">{phoneError}</p>}
        </div>
        <input placeholder="Email (optional)" type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
        <div className="space-y-1 text-sm">
          {AUDIENCES.filter(([value]) => value !== "all_opted_in").map(([value, label]) => (
            <label key={value} className="flex items-center gap-2">
              <input className="w-auto" type="checkbox" checked={segments.includes(value)} onChange={() => toggle(value)} />
              {label}
            </label>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input className="w-auto" type="checkbox" checked={optIn} onChange={(event) => setOptIn(event.target.checked)} />
          Patient explicitly opted in to WhatsApp
        </label>
        {optIn && (
          <div>
            <input placeholder="Where was consent collected?" value={source} aria-invalid={Boolean(sourceError)} onChange={(event) => { setSource(event.target.value); setSourceError(""); }} />
            {sourceError && <p className="mt-1 text-xs text-clay">{sourceError}</p>}
          </div>
        )}
        {error && <p className="text-sm text-clay" role="alert">{error}</p>}
        <div className="flex gap-2">
          <button className="primary" type="submit" disabled={saving} aria-busy={saving}>{saving ? "Saving…" : "Save"}</button>
          <button className="secondary" type="button" onClick={onClose} disabled={saving}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
