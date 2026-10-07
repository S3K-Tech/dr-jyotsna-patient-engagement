import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AppointmentForm } from "../components/AppointmentForm";
import { AppointmentStatus } from "../components/AppointmentStatus";
import { PageHeader } from "../components/Layout";
import { api, friendlyError } from "../services/api";
import { appointmentTypeLabel, formatVisitDate, formatVisitTime, type Appointment } from "../types";

export function AppointmentDetailPage() {
  const { id } = useParams();
  const [appointment, setAppointment] = useState<Appointment | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [pending, setPending] = useState<null | "complete" | "cancel">(null);
  const lock = useRef(false);

  function load() {
    return api<Appointment>(`/api/appointments/${id}`)
      .then((next) => {
        setAppointment(next);
        setError("");
      })
      .catch((err: unknown) => setError(friendlyError(err, "That appointment could not be loaded.")));
  }

  useEffect(() => {
    load();
  }, [id]);

  async function markCompleted() {
    if (lock.current || !appointment) return;
    lock.current = true;
    setPending("complete");
    setError("");
    setNotice("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "completed" }),
      });
      setAppointment(updated);
      setNotice("Marked as completed.");
    } catch (err) {
      setError(friendlyError(err, "The appointment could not be updated. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function cancelAppointment() {
    if (lock.current || !appointment) return;
    lock.current = true;
    setPending("cancel");
    setError("");
    setNotice("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}/cancel`, { method: "POST" });
      setAppointment(updated);
      setConfirmCancel(false);
      setNotice("Appointment cancelled.");
    } catch (err) {
      setError(friendlyError(err, "The appointment could not be cancelled. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  if (!appointment) {
    return <p>{error || "Loading appointment…"}</p>;
  }

  const canComplete = appointment.status !== "completed" && appointment.status !== "cancelled";
  const canCancel = appointment.status !== "cancelled";

  return (
    <div>
      <Link className="text-sm text-tide underline" to="/appointments">
        Back to appointments
      </Link>
      <PageHeader title={appointment.patient_name} />
      {notice && (
        <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="mb-4 text-sm text-clay" role="alert">
          {error}
        </p>
      )}
      <section className="panel space-y-2 p-5 text-sm">
        <p>Phone {appointment.patient_phone}</p>
        <p>Appointment {appointmentTypeLabel(appointment.appointment_type)}</p>
        <p>Date {formatVisitDate(appointment.start_time)}</p>
        <p>Start time {formatVisitTime(appointment.start_time)}</p>
        <p>End time {formatVisitTime(appointment.end_time)}</p>
        <p>
          Status <AppointmentStatus value={appointment.status} />
        </p>
        <p>Notes {appointment.notes.trim() ? appointment.notes : "No notes."}</p>
      </section>
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          className="primary"
          type="button"
          disabled={pending !== null}
          onClick={() => {
            setNotice("");
            setEditing(true);
          }}
        >
          Edit appointment
        </button>
        {canComplete && (
          <button className="secondary" type="button" disabled={pending !== null} aria-busy={pending === "complete"} onClick={markCompleted}>
            {pending === "complete" ? "Saving…" : "Mark completed"}
          </button>
        )}
        {canCancel && !confirmCancel && (
          <button
            className="secondary"
            type="button"
            disabled={pending !== null}
            onClick={() => {
              setError("");
              setConfirmCancel(true);
            }}
          >
            Cancel appointment
          </button>
        )}
      </div>
      {confirmCancel && canCancel && (
        <div className="panel mt-4 max-w-lg space-y-3 p-5">
          <p className="text-sm">Cancel this appointment? It will stay on the patient&apos;s record as cancelled.</p>
          <div className="flex flex-wrap gap-2">
            <button className="primary" type="button" disabled={pending !== null} aria-busy={pending === "cancel"} onClick={cancelAppointment}>
              {pending === "cancel" ? "Cancelling…" : "Yes, cancel appointment"}
            </button>
            <button className="secondary" type="button" disabled={pending !== null} onClick={() => setConfirmCancel(false)}>
              Keep appointment
            </button>
          </div>
        </div>
      )}
      {editing && (
        <AppointmentForm
          mode="edit"
          initial={appointment}
          onClose={() => setEditing(false)}
          onSaved={(saved) => {
            setAppointment(saved);
            setEditing(false);
            setNotice("Appointment saved.");
          }}
        />
      )}
    </div>
  );
}
