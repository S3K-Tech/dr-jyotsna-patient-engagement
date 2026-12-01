import { FormEvent, useEffect, useRef, useState } from "react";
import { ModalOverlay } from "./ModalOverlay";
import { QuarterHourSelect } from "./QuarterHourSelect";
import {
  addClinicMinutes,
  clinicDateInput,
  clinicIso,
  clinicTimeInput,
  formatClinicTime,
  visitTimeError,
} from "../lib/clinicTime";
import { clinicTimeError, clinicVisitRangeError, snapDuration } from "../lib/appointmentTime";
import { CLINIC_LOCATIONS, DEFAULT_CLINIC_LOCATION, appointmentClinicLane, type ClinicLocationId } from "../lib/clinicLocations";
import { api, friendlyError } from "../services/api";
import { APPOINTMENT_TYPES, type Appointment, type AppointmentTypeSetting, type Patient } from "../types";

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
  typeSettings = [],
  consultationRequestId,
  lockedPatient,
  initialNotes = "",
  initialType = "",
  initialDate = "",
  initialStart = "",
  initialLocation = "",
}: {
  mode: "create" | "edit";
  initial?: Appointment;
  onClose: () => void;
  onSaved: (appointment: Appointment) => void;
  durationMinutes?: number;
  typeSettings?: AppointmentTypeSetting[];
  consultationRequestId?: string;
  lockedPatient?: { id: string; name: string; phone_number: string };
  initialNotes?: string;
  initialType?: string;
  initialDate?: string;
  initialStart?: string;
  initialLocation?: string;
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
  const [customTypeName, setCustomTypeName] = useState(initial?.custom_type_name || "");
  const [date, setDate] = useState(initial ? clinicDateInput(initial.start_time) : initialDate);
  const [startTime, setStartTime] = useState(initial ? clinicTimeInput(initial.start_time) : initialStart);
  const [endTime, setEndTime] = useState(
    initial ? clinicTimeInput(initial.end_time) : suggestedEnd(initialDate, initialStart, lengthFor(initialType, typeSettings, durationMinutes)),
  );
  const [notes, setNotes] = useState(initial?.notes || initialNotes);
  const [clinicLocation, setClinicLocation] = useState<ClinicLocationId>(
    initial ? appointmentClinicLane(initial) : appointmentClinicLane({ clinic_location: initialLocation || DEFAULT_CLINIC_LOCATION }),
  );
  const [patientError, setPatientError] = useState("");
  const [typeError, setTypeError] = useState("");
  const [customError, setCustomError] = useState("");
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

  function visitLength(type = appointmentType) {
    return lengthFor(type, typeSettings, durationMinutes);
  }

  function onStartChange(value: string) {
    setStartTime(value);
    setStartError("");
    setEndError("");
    if (!date || !value) return;
    const end = addClinicMinutes(date, value, visitLength());
    if (end) setEndTime(end.time);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    const nextPatient = patient ? "" : "Choose a patient from the list.";
    const nextType = appointmentType ? "" : "Choose the appointment type.";
    const nextCustom = appointmentType === "other" && !customTypeName.trim() ? "Enter a name for this appointment." : "";
    const nextDate = date ? "" : "Choose a date.";
    const originalStart = initial ? clinicTimeInput(initial.start_time) : "";
    const originalEnd = initial ? clinicTimeInput(initial.end_time) : "";
    const length = visitLength();
    const nextStart = startTime ? clinicTimeError(startTime, originalStart, "appointment-start", length) : "Choose a start time.";
    const nextEnd = endTime ? clinicTimeError(endTime, originalEnd, "appointment-end", length) : "Choose an end time.";
    let orderError = "";
    if (date && startTime && endTime && !nextStart && !nextEnd) {
      orderError = visitTimeError(clinicIso(date, startTime), clinicIso(date, endTime));
      if (!orderError) orderError = clinicVisitRangeError(startTime, endTime, originalStart, originalEnd);
    }
    setPatientError(nextPatient);
    setTypeError(nextType);
    setCustomError(nextCustom);
    setDateError(nextDate);
    setStartError(nextStart);
    setEndError(orderError || nextEnd);
    if (nextPatient || nextType || nextCustom || nextDate || nextStart || nextEnd || orderError) return;

    lock.current = true;
    setSaving(true);
    setError("");
    const payload = {
      patient_id: patient?.id,
      appointment_type: appointmentType,
      custom_type_name: appointmentType === "other" ? customTypeName.trim() : "",
      start_time: clinicIso(date, startTime),
      end_time: clinicIso(date, endTime),
      notes,
      clinic_location: clinicLocation,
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

  const titleId = "appointment-form-title";
  return (
    <ModalOverlay labelledBy={titleId}>
      <form className="panel relative z-10 max-h-[90vh] w-full max-w-lg space-y-3 overflow-auto p-6" noValidate onSubmit={onSubmit}>
        <h2 id={titleId} className="font-display text-3xl">{mode === "create" ? "New appointment" : "Edit appointment"}</h2>
        <p className="text-sm text-ink/60">Times are India time.</p>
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
              const next = event.target.value;
              setAppointmentType(next);
              setTypeError("");
              if (next !== "other") setCustomError("");
              if (!endTime && date && startTime) {
                const end = addClinicMinutes(date, startTime, visitLength(next));
                if (end) setEndTime(end.time);
              }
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
          {appointmentType === "other" && (
            <div className="mt-2">
              <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-custom-type">
                Appointment name
              </label>
              <input
                id="appointment-custom-type"
                value={customTypeName}
                maxLength={80}
                aria-invalid={Boolean(customError)}
                placeholder="For example, CT Scan Review"
                onChange={(event) => {
                  setCustomTypeName(event.target.value);
                  setCustomError("");
                }}
              />
              {customError && <p className="mt-1 text-xs text-clay">{customError}</p>}
            </div>
          )}
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="appointment-location">
            Clinic location
          </label>
          <select
            id="appointment-location"
            className="is-set"
            value={clinicLocation}
            onChange={(event) => setClinicLocation(event.target.value as ClinicLocationId)}
          >
            {CLINIC_LOCATIONS.map((location) => (
              <option key={location.id} value={location.id}>
                {location.label}
              </option>
            ))}
          </select>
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
            <QuarterHourSelect
              id="appointment-start"
              label="Start time"
              value={startTime}
              invalid={Boolean(startError)}
              kind="appointment-start"
              durationMinutes={visitLength()}
              onChange={onStartChange}
            />
            {startError && <p className="mt-1 text-xs text-clay">{startError}</p>}
          </div>
          <div>
            <QuarterHourSelect
              id="appointment-end"
              label="End time"
              value={endTime}
              invalid={Boolean(endError)}
              kind="appointment-end"
              durationMinutes={visitLength()}
              onChange={(value) => {
                setEndTime(value);
                setEndError("");
              }}
            />
            {endError && <p className="mt-1 text-xs text-clay">{endError}</p>}
          </div>
        </div>
        <p className="text-xs text-ink/60">
          Morning: 8:00 AM (2 hours) and 10:00 AM (1 hour). Afternoon: 11:00 AM–3:00 PM every 15 minutes.
          Evening: 6:30 PM–9:00 PM every 15 minutes. No appointments from 3:00 PM–6:30 PM.
        </p>
        {date && startTime && (
          <p className="text-sm text-ink/70">
            Saved in India time as {formatClinicTime(clinicIso(date, startTime))}
            {endTime ? ` – ${formatClinicTime(clinicIso(date, endTime))}` : ""}.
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
    </ModalOverlay>
  );
}

function lengthFor(type: string, settings: AppointmentTypeSetting[], fallback: number) {
  return snapDuration(settings.find((item) => item.appointment_type === type)?.duration_minutes ?? fallback);
}

function suggestedEnd(date: string, start: string, minutes: number) {
  if (!date || !start) return "";
  return addClinicMinutes(date, start, minutes)?.time ?? "";
}
