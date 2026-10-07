import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AppointmentStatus } from "../components/AppointmentStatus";
import { PageHeader, StatusBadge, when } from "../components/Layout";
import { api, friendlyError } from "../services/api";
import { appointmentTypeLabel, formatVisitDate, formatVisitTime, type Appointment, type Patient } from "../types";

type History = {
  messages: Array<{
    id: string;
    direction: string;
    content: string;
    status: string;
    created_at: string;
  }>;
};

function splitAppointments(items: Appointment[]) {
  const now = Date.now();
  const active = new Set(["scheduled", "confirmed", "rescheduled"]);
  const upcoming = items
    .filter((item) => active.has(item.status) && new Date(item.start_time).getTime() >= now)
    .sort((a, b) => a.start_time.localeCompare(b.start_time));
  const upcomingIds = new Set(upcoming.map((item) => item.id));
  const past = items
    .filter((item) => !upcomingIds.has(item.id))
    .sort((a, b) => b.start_time.localeCompare(a.start_time));
  return { upcoming, past };
}

function AppointmentList({ items, empty }: { items: Appointment[]; empty: string }) {
  if (items.length === 0) {
    return <p className="mt-2 text-sm text-ink/60">{empty}</p>;
  }
  return (
    <ul className="mt-2 space-y-3 text-sm">
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
          <div>
            <p className="font-medium">{appointmentTypeLabel(item.appointment_type)}</p>
            <p className="text-ink/70">
              {formatVisitDate(item.start_time)} · {formatVisitTime(item.start_time)}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <AppointmentStatus value={item.status} />
            <Link className="underline" to={`/appointments/${item.id}`}>
              View
            </Link>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function PatientDetailPage() {
  const { id } = useParams();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [appointments, setAppointments] = useState<Appointment[] | null>(null);
  const [appointmentsError, setAppointmentsError] = useState("");
  const [source, setSource] = useState("Front desk");
  const [sourceError, setSourceError] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState<null | "opt-in" | "opt-out">(null);
  const lock = useRef(false);

  function load() {
    return Promise.all([api<Patient>(`/api/patients/${id}`), api<History>(`/api/patients/${id}/history`)])
      .then(([nextPatient, nextHistory]) => {
        setPatient(nextPatient);
        setHistory(nextHistory);
      })
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, [id]);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setAppointments(null);
    setAppointmentsError("");
    api<{ items: Appointment[] }>(`/api/appointments?patient_id=${id}`)
      .then((result) => {
        if (active) setAppointments(result.items);
      })
      .catch((err: unknown) => {
        if (active) setAppointmentsError(friendlyError(err, "Appointments could not be loaded."));
      });
    return () => {
      active = false;
    };
  }, [id]);

  async function opt(path: "opt-in" | "opt-out", body?: object) {
    if (lock.current) return;
    if (path === "opt-in" && !source.trim()) {
      setSourceError("Say where this consent was collected.");
      return;
    }
    lock.current = true;
    setPending(path);
    setSourceError("");
    setError("");
    try {
      await api(`/api/patients/${id}/${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  if (!patient) {
    return <p>{error || "Loading patient…"}</p>;
  }

  return (
    <div>
      <PageHeader title={patient.name} />
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="panel space-y-2 p-5 text-sm">
          <p>Phone {patient.phone_number}</p>
          <p>Email {patient.email || "—"}</p>
          <p>Status <StatusBadge value={patient.status} /></p>
          <p>Preferences {patient.segments.join(", ") || "None"}</p>
          <p>Last interaction {when(patient.last_interaction_at)}</p>
        </section>
        <section className="panel space-y-3 p-5">
          <h2 className="font-display text-2xl">WhatsApp consent</h2>
          {patient.consent ? (
            <div className="text-sm">
              <p>Opted in: {patient.whatsapp_opt_in ? "Yes" : "No"}</p>
              <p>Source: {patient.consent.consent_source || "—"}</p>
              <p>Consent time: {when(patient.consent.consent_timestamp)}</p>
              <p>Opted out: {when(patient.consent.opted_out_at)}</p>
            </div>
          ) : (
            <p className="text-sm">No WhatsApp consent on file.</p>
          )}
          <div>
            <input
              value={source}
              aria-invalid={Boolean(sourceError)}
              onChange={(event) => {
                setSource(event.target.value);
                setSourceError("");
              }}
            />
            {sourceError && <p className="mt-1 text-xs text-clay">{sourceError}</p>}
          </div>
          <div className="flex gap-2">
            <button className="primary" type="button" disabled={pending !== null} aria-busy={pending === "opt-in"} onClick={() => opt("opt-in", { consent_source: source })}>
              {pending === "opt-in" ? "Saving…" : "Record opt-in"}
            </button>
            <button className="secondary" type="button" disabled={pending !== null} aria-busy={pending === "opt-out"} onClick={() => opt("opt-out")}>
              {pending === "opt-out" ? "Saving…" : "Record opt-out"}
            </button>
          </div>
        </section>
      </div>
      <section className="panel mt-4 p-5">
        <h2 className="font-display text-2xl">Appointments</h2>
        {appointmentsError && <p className="mt-3 text-sm text-clay">{appointmentsError}</p>}
        {!appointments && !appointmentsError && <p className="mt-3 text-sm text-ink/60">Loading appointments…</p>}
        {appointments && (
          <>
            <h3 className="mt-4 text-sm font-medium">Upcoming appointments</h3>
            <AppointmentList items={splitAppointments(appointments).upcoming} empty="No upcoming appointments." />
            <h3 className="mt-5 text-sm font-medium">Past appointments</h3>
            <AppointmentList items={splitAppointments(appointments).past} empty="No past appointments." />
          </>
        )}
      </section>
      <section className="panel mt-4 p-5">
        <h2 className="font-display text-2xl">Communication history</h2>
        <ul className="mt-3 space-y-3 text-sm">
          {(history?.messages ?? []).map((message) => (
            <li key={message.id} className="border-t border-line pt-3">
              <p className="text-ink/60">{message.direction} · {message.status} · {when(message.created_at)}</p>
              <p>{message.content}</p>
            </li>
          ))}
          {history && history.messages.length === 0 && <li className="text-ink/60">No messages yet.</li>}
        </ul>
      </section>
    </div>
  );
}
