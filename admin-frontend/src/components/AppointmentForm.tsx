import { FormEvent, useEffect, useRef, useState } from "react";
import {
  addClinicMinutes,
  clinicDateInput,
  clinicIso,
  clinicTimeInput,
  formatClinicTime,
  visitTimeError,
} from "../lib/clinicTime";
import { api, friendlyError } from "../services/api";
import { APPOINTMENT_TYPES, type Appointment, type Patient } from "../types";

type PickedPatient = {
  id: string;
  name: string;
  phone_number: string;
};

export function AppointmentForm({
  mode,
  initial,
  onClose,
  onSaved,
  durationMinutes = 30,
  bufferMinutes = 60,
  consultationRequestId,
  lockedPatient,
  initialNotes = "",
  initialType = "",
}: {
  mode: "create" | "edit";
  initial?: Appointment;
  onClose: () => void;
  onSaved: (appointment: Appointment) => void;
  durationMinutes?: number;
  bufferMinutes?: number;
  consultationRequestId?: string;
  lockedPatient?: { id: string; name: string; phone_number: string };
  initialNotes?: string;
  initialType?: string;
}) {
  const [patient, setPatient] = useState<PickedPatient | null>(
    lockedPatient ??
      (initial
        ? { id: initial.patient_id, name: initial.patient_name, phone_number: initial.patient_phone }
        : null),
  );
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Patient[]>([]);
  const [searching, setSearching] = useState(!initial);
  const [searched, setSearched] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [appointmentType, setAppointmentType] = useState(initial?.appointment_type || initialType);
  const [date, setDate] = useState(initial ? clinicDateInput(initial.start_time) : "");
  const [startTime, setStartTime] = useState(initial ? clinicTimeInput(initial.start_time) : "");
  const [endTime, setEndTime] = useState(initial ? clinicTimeInput(initial.end_time) : "");
  const [notes, setNotes] = useState(initial?.notes || initialNotes);
  const [patientError, setPatientError] = useState("");
  const [typeError, setTypeError] = useState("");
  const [dateError, setDateError] = useState("");
  const [startError, setStartError] = useState("");
  const [endError, setEndError] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);
  const requestId = useRef(0);

  useEffect(() => {
    if (patient) return;
    const handle = window.setTimeout(() => {
      const id = ++requestId.current;
      setSearching(true);
      setSearchError("");
      const params = new URLSearchParams({ limit: "20" });
      if (query.trim()) params.set("search", query.trim());
      api<{ items: Patient[] }>(`/api/patients?${params.toString()}`)
        .then((result) => {
          if (id === requestId.current) setResults(result.items);
        })
        .catch((err: unknown) => {
          if (id === requestId.current) {
            setResults([]);
            setSearchError(friendlyError(err, "Patients could not be loaded. Try again."));
          }
        })
        .finally(() => {
          if (id === requestId.current) {
            setSearching(false);
            setSearched(true);
          }
        });
    }, 200);
    return () => window.clearTimeout(handle);
  }, [query, patient]);

  function onStartChange(value: string) {
    setStartTime(value);
    setStartError("");
    if (endTime || !date || !value) return;
    const end = addClinicMinutes(date, value, durationMinutes);
    if (end) setEndTime(end.time);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    const nextPatient = patient ? "" : "Choose a patient from the list.";
    const nextType = appointmentType ? "" : "Choose the appointment type.";
    const nextDate = date ? "" : "Choose a date.";
    const nextStart = startTime ? "" : "Choose a start time.";
    const nextEnd = endTime ? "" : "Choose an end time.";
    let orderError = "";
    if (date && startTime && endTime) {
      orderError = visitTimeError(clinicIso(date, startTime), clinicIso(date, endTime));
    }
    setPatientError(nextPatient);
    setTypeError(nextType);
    setDateError(nextDate);
    setStartError(nextStart);
    setEndError(orderError || nextEnd);
    if (nextPatient || nextType || nextDate || nextStart || nextEnd || orderError) return;

    lock.current = true;
    setSaving(true);
    setError("");
    const payload = {
      patient_id: patient?.id,
      appointment_type: appointmentType,
      start_time: clinicIso(date, startTime),
      end_time: clinicIso(date, endTime),
      notes,
      ...(consultationRequestId ? { consultation_request_id: consultationRequestId } : {}),
    };
    try {
      const saved = await api<Appointment>(mode === "create" ? "/api/appointments" : `/api/appointments/${initial?.id}`, {
        method: mode === "create" ? "POST" : "PATCH",
        body: JSON.stringify(payload),
      });
      onSaved(saved);
    } catch (err) {
      setError(friendlyError(err, "The appointment could not be saved. Please try again."));
      lock.current = false;
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4">
      <form className="panel max-h-[90vh] w-full max-w-lg space-y-3 overflow-auto p-6" noValidate onSubmit={onSubmit}>
        <h2 className="font-display text-3xl">{mode === "create" ? "New appointment" : "Edit appointment"}</h2>
        <p className="text-sm text-ink/60">
          Times are India time. This visit holds {bufferMinutes} minutes of rest before and after.
        </p>
        <div>
          <span className="mb-1 block text-sm text-ink/70">Patient</span>
          {patient ? (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-line bg-paper px-3 py-2">
              <span>
                <span className="block text-sm font-medium">{patient.name}</span>
                <span className="block text-sm text-ink/60">{patient.phone_number}</span>
              </span>
              <button
                className="secondary"
                type="button"
                disabled={saving || Boolean(consultationRequestId)}
                onClick={() => {
                  setPatient(null);
                  setQuery("");
                  setPatientError("");
                  setResults([]);
                  setSearching(true);
                  setSearched(false);
                }}
              >
                Change
              </button>
            </div>
          ) : (
            <>
              <input
                placeholder="Search patients by name or phone"
                value={query}
                autoComplete="off"
                aria-invalid={Boolean(patientError)}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setPatientError("");
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter") event.preventDefault();
                }}
              />
              <div className="mt-2 max-h-40 overflow-auto rounded-xl border border-line" role="status" aria-live="polite">
                {searching && <p className="px-3 py-2 text-sm text-ink/60">Searching patients…</p>}
                {searchError && <p className="px-3 py-2 text-sm text-clay">{searchError}</p>}
                {!searching && searched && !searchError && results.length === 0 && (
                  <p className="px-3 py-2 text-sm text-ink/60">No patient matches. Add them on the Patients page first.</p>
                )}
                {!searching &&
                  results.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className="block w-full border-t border-line px-3 py-2 text-left text-sm first:border-t-0 hover:bg-paper"
                      onClick={() => {
                        setPatient({ id: item.id, name: item.name, phone_number: item.phone_number });
                        setPatientError("");
                      }}
                    >
                      <span className="block font-medium">{item.name}</span>
                      <span className="text-ink/60">{item.phone_number}</span>
                    </button>
                  ))}
              </div>
            </>
          )}
          {patientError && <p className="mt-1 text-xs text-clay">{patientError}</p>}
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-type">
            Appointment type
          </label>
          <select
            id="appointment-type"
            className={appointmentType ? "is-set" : ""}
            value={appointmentType}
            aria-invalid={Boolean(typeError)}
            onChange={(event) => {
              setAppointmentType(event.target.value);
              setTypeError("");
            }}
          >
            <option value="">Choose a type</option>
            {APPOINTMENT_TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          {typeError && <p className="mt-1 text-xs text-clay">{typeError}</p>}
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-date">
              Date
            </label>
            <input
              id="appointment-date"
              type="date"
              value={date}
              aria-invalid={Boolean(dateError)}
              onChange={(event) => {
                setDate(event.target.value);
                setDateError("");
              }}
            />
            {dateError && <p className="mt-1 text-xs text-clay">{dateError}</p>}
          </div>
          <div>
            <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-start">
              Start time
            </label>
            <input
              id="appointment-start"
              type="time"
              value={startTime}
              aria-invalid={Boolean(startError)}
              onChange={(event) => onStartChange(event.target.value)}
            />
            {startError && <p className="mt-1 text-xs text-clay">{startError}</p>}
          </div>
          <div>
            <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-end">
              End time
            </label>
            <input
              id="appointment-end"
              type="time"
              value={endTime}
              aria-invalid={Boolean(endError)}
              onChange={(event) => {
                setEndTime(event.target.value);
                setEndError("");
              }}
            />
            {endError && <p className="mt-1 text-xs text-clay">{endError}</p>}
          </div>
        </div>
        {date && startTime && (
          <p className="text-sm text-ink/70">
            Saved in India time as {formatClinicTime(clinicIso(date, startTime))}
            {endTime ? `–${formatClinicTime(clinicIso(date, endTime))}` : ""}.
          </p>
        )}
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-notes">
            Notes (optional)
          </label>
          <textarea id="appointment-notes" rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </div>
        {error && (
          <p className="text-sm text-clay" role="alert">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <button className="primary" type="submit" disabled={saving} aria-busy={saving}>
            {saving ? (mode === "create" ? "Creating…" : "Saving…") : mode === "create" ? "Create appointment" : "Save changes"}
          </button>
          <button className="secondary" type="button" onClick={onClose} disabled={saving}>
            Close
          </button>
        </div>
      </form>
    </div>
  );
}
