import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AppointmentForm } from "../components/AppointmentForm";
import { AppointmentStatus } from "../components/AppointmentStatus";
import { PageHeader } from "../components/Layout";
import { api, friendlyError } from "../services/api";
import {
  appointmentTypeLabel,
  formatVisitDate,
  formatVisitTime,
  type Appointment,
  type AppointmentReminder,
} from "../types";

function reminderFor(appointment: Appointment, window: string): AppointmentReminder | undefined {
  return (appointment.reminders || []).find((item) => item.window === window);
}

export function AppointmentDetailPage() {
  const { id } = useParams();
  const [appointment, setAppointment] = useState<Appointment | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [pending, setPending] = useState<null | "complete" | "cancel" | "remind-24h" | "remind-2h">(null);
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

  async function sendReminder(window: "24h" | "2h") {
    if (lock.current || !appointment) return;
    lock.current = true;
    setPending(window === "24h" ? "remind-24h" : "remind-2h");
    setError("");
    setNotice("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}/reminders/${window}/send`, {
        method: "POST",
      });
      setAppointment(updated);
      setNotice(`WhatsApp ${window} reminder sent.`);
    } catch (err) {
      setError(friendlyError(err, "The WhatsApp reminder could not be sent."));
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
  const reminder24 = reminderFor(appointment, "24h");
  const reminder2 = reminderFor(appointment, "2h");
  const upcoming =
    appointment.status === "scheduled" ||
    appointment.status === "confirmed" ||
    appointment.status === "rescheduled";
  const canSend24 = upcoming && reminder24?.status !== "Sent" && reminder24?.status !== "Delivered" && reminder24?.status !== "Not applicable";
  const canSend2 = upcoming && reminder2?.status !== "Sent" && reminder2?.status !== "Delivered" && reminder2?.status !== "Not applicable";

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
      <section className="panel mt-4 space-y-2 p-5 text-sm">
        <h2 className="font-medium text-ink">WhatsApp reminders</h2>
        <p>Patient WhatsApp {appointment.patient_phone || "Not on file"}</p>
        <p>24-hour reminder: {reminder24?.status || "Not applicable"}</p>
        <p>2-hour reminder: {reminder2?.status || "Not applicable"}</p>
        {(reminder24?.error_message || reminder2?.error_message) && (
          <p className="text-clay">
            {reminder24?.error_message || reminder2?.error_message}
          </p>
        )}
        <div className="flex flex-wrap gap-2 pt-1">
          {canSend24 && (
            <button
              className="secondary"
              type="button"
              disabled={pending !== null}
              aria-busy={pending === "remind-24h"}
              onClick={() => sendReminder("24h")}
            >
              {pending === "remind-24h" ? "Sending…" : "Send 24-hour reminder now"}
            </button>
          )}
          {canSend2 && (
            <button
              className="secondary"
              type="button"
              disabled={pending !== null}
              aria-busy={pending === "remind-2h"}
              onClick={() => sendReminder("2h")}
            >
              {pending === "remind-2h" ? "Sending…" : "Send 2-hour reminder now"}
            </button>
          )}
        </div>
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
