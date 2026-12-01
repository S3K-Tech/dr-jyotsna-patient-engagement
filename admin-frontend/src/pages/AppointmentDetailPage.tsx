import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AppointmentForm } from "../components/AppointmentForm";
import { AppointmentStatus } from "../components/AppointmentStatus";
import { PageHeader } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { appointmentEditNotice, canConfirmAppointment } from "../lib/appointmentStatus";
import { whatsappConfirmation, whatsappConfirmationSummary, whatsappFeedbackSummary } from "../lib/appointmentWhatsApp";
import { api, friendlyError } from "../services/api";
import {
  APPOINTMENT_NOTIFICATION_LABELS,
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
  const { admin } = useAuth();
  const { id } = useParams();
  const [appointment, setAppointment] = useState<Appointment | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [pending, setPending] = useState<null | "confirm" | "complete" | "cancel" | "remind-24h" | "remind-1h">(null);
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

  async function confirmAppointment() {
    if (lock.current || !appointment) return;
    lock.current = true;
    setPending("confirm");
    setError("");
    setNotice("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "confirmed" }),
      });
      setAppointment(updated);
      setNotice("Appointment confirmed.");
    } catch (err) {
      setError(friendlyError(err, "The appointment could not be confirmed. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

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

  async function sendReminder(window: "24h" | "1h") {
    if (lock.current || !appointment) return;
    lock.current = true;
    setPending(window === "24h" ? "remind-24h" : "remind-1h");
    setError("");
    setNotice("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}/reminders/${window}/send`, {
        method: "POST",
      });
      setAppointment(updated);
      setNotice(window === "24h" ? "WhatsApp 24-hour reminder sent." : "WhatsApp 1-hour reminder sent.");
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

  const canConfirm = canConfirmAppointment(appointment.status) && can(admin, "appointments.confirm");
  const canEdit = can(admin, "appointments.edit");
  const canCancelVisit = can(admin, "appointments.cancel");
  const canComplete = appointment.status !== "completed" && appointment.status !== "cancelled";
  const canCancel = appointment.status !== "cancelled";
  const reminder24 = reminderFor(appointment, "24h");
  const reminder1 = reminderFor(appointment, "1h");
  const upcoming =
    appointment.status === "scheduled" ||
    appointment.status === "confirmed" ||
    appointment.status === "rescheduled";
  const canSend24 = upcoming && reminder24?.status !== "Sent" && reminder24?.status !== "Delivered" && reminder24?.status !== "Not applicable";
  const canSend1 = upcoming && reminder1?.status !== "Sent" && reminder1?.status !== "Delivered" && reminder1?.status !== "Not applicable";
  const dryRun = [reminder24, reminder1].some((item) => item?.whatsapp_message_id?.startsWith("dry-run:"));
  const updates = appointment.notifications || [];
  const updateDryRun = updates.some((item) => item.whatsapp_message_id?.startsWith("dry-run:"));
  const confirmation = whatsappConfirmation(appointment);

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
        <p>Appointment {appointmentTypeLabel(appointment.appointment_type, appointment.custom_type_name)}</p>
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
        <p>1-hour reminder: {reminder1?.status || "Not applicable"}</p>
        {reminder24?.error_message && <p className="text-clay">24-hour reminder: {reminder24.error_message}</p>}
        {reminder1?.error_message && <p className="text-clay">1-hour reminder: {reminder1.error_message}</p>}
        {dryRun && <p>Recorded as a local dry run. No WhatsApp message was sent.</p>}
        <div className="flex flex-wrap gap-2 pt-1">
          {canEdit && canSend24 && (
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
          {canEdit && canSend1 && (
            <button
              className="secondary"
              type="button"
              disabled={pending !== null}
              aria-busy={pending === "remind-1h"}
              onClick={() => sendReminder("1h")}
            >
              {pending === "remind-1h" ? "Sending…" : "Send 1-hour reminder now"}
            </button>
          )}
        </div>
      </section>
      <section className="panel mt-4 space-y-2 p-5 text-sm">
        <h2 className="font-medium text-ink">WhatsApp confirmation</h2>
        <p>Status {whatsappConfirmationSummary(confirmation)}</p>
        {confirmation?.whatsapp_message_id && !confirmation.whatsapp_message_id.startsWith("dry-run:") && (
          <p>WhatsApp message id {confirmation.whatsapp_message_id}</p>
        )}
        {confirmation?.error_message && <p className="text-clay">{confirmation.error_message}</p>}
      </section>
      <section className="panel mt-4 space-y-2 p-5 text-sm">
        <h2 className="font-medium text-ink">WhatsApp updates</h2>
        {updates.length === 0 && <p>No appointment update has been recorded.</p>}
        {updates.map((item) => (
          <div key={item.id}>
            <p>
              {APPOINTMENT_NOTIFICATION_LABELS[item.event] || item.event}: {item.status}
            </p>
            {item.error_message && (
              <p className="text-clay">
                {APPOINTMENT_NOTIFICATION_LABELS[item.event] || item.event}: {item.error_message}
              </p>
            )}
          </div>
        ))}
        {updateDryRun && <p>Recorded as a local dry run. No WhatsApp message was sent.</p>}
      </section>
      <section className="panel mt-4 space-y-2 p-5 text-sm">
        <h2 className="font-medium text-ink">WhatsApp feedback</h2>
        <p>Feedback request: {whatsappFeedbackSummary(appointment.feedback)}</p>
        {appointment.feedback?.error_message && <p className="text-clay">{appointment.feedback.error_message}</p>}
        {appointment.feedback?.whatsapp_message_id?.startsWith("dry-run:") && (
          <p>Recorded as a local dry run. No WhatsApp message was sent.</p>
        )}
      </section>
      <div className="mt-4 flex flex-wrap gap-2">
        {canConfirm && (
          <button
            className="primary"
            type="button"
            disabled={pending !== null}
            aria-busy={pending === "confirm"}
            onClick={confirmAppointment}
          >
            {pending === "confirm" ? "Confirming…" : "Confirm appointment"}
          </button>
        )}
        {canEdit && (
          <button
            className="secondary"
            type="button"
            disabled={pending !== null}
            onClick={() => {
              setNotice("");
              setEditing(true);
            }}
          >
            Edit appointment
          </button>
        )}
        {canEdit && canComplete && (
          <button className="secondary" type="button" disabled={pending !== null} aria-busy={pending === "complete"} onClick={markCompleted}>
            {pending === "complete" ? "Saving…" : "Mark completed"}
          </button>
        )}
        {canCancelVisit && canCancel && !confirmCancel && (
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
      {confirmCancel && canCancelVisit && canCancel && (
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
            setNotice(appointmentEditNotice(appointment, saved));
            setAppointment(saved);
            setEditing(false);
          }}
        />
      )}
    </div>
  );
}
