import { Link } from "react-router-dom";
import { AppointmentStatus } from "./AppointmentStatus";
import { appointmentTypeLabel, formatVisitDate, formatVisitTime, type Appointment } from "../types";

export function AppointmentPanel({
  appointment,
  error,
  pending,
  onClose,
  onReschedule,
  onComplete,
  onCancel,
}: {
  appointment: Appointment;
  error: string;
  pending: string | null;
  onClose: () => void;
  onReschedule: () => void;
  onComplete: () => void;
  onCancel: () => void;
}) {
  const canChange = appointment.status !== "cancelled" && appointment.status !== "completed";
  return (
    <aside className="fixed inset-y-0 right-0 z-20 flex w-full max-w-md flex-col border-l border-line bg-white p-5 shadow-xl" aria-label="Appointment details">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-3xl">{appointment.patient_name}</h2>
          <p className="text-sm text-ink/70">{appointment.patient_phone}</p>
        </div>
        <button type="button" className="secondary" onClick={onClose}>Close</button>
      </div>
      {error && <p className="mb-3 text-sm text-clay" role="alert">{error}</p>}
      <dl className="space-y-2 text-sm">
        <div>
          <dt className="text-ink/60">When</dt>
          <dd>{formatVisitDate(appointment.start_time)} · {formatVisitTime(appointment.start_time)}–{formatVisitTime(appointment.end_time)}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Appointment</dt>
          <dd>{appointmentTypeLabel(appointment.appointment_type)}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Status</dt>
          <dd><AppointmentStatus value={appointment.status} /></dd>
        </div>
        {appointment.notes && (
          <div>
            <dt className="text-ink/60">Notes</dt>
            <dd>{appointment.notes}</dd>
          </div>
        )}
      </dl>
      <div className="mt-5 flex flex-wrap gap-2">
        {canChange && (
          <>
            <button type="button" className="secondary" onClick={onReschedule} disabled={pending !== null}>Reschedule</button>
            <button type="button" className="secondary" onClick={onComplete} disabled={pending !== null}>
              {pending === "complete" ? "Saving…" : "Mark completed"}
            </button>
            <button type="button" className="secondary" onClick={onCancel} disabled={pending !== null}>
              {pending === "cancel" ? "Cancelling…" : "Cancel visit"}
            </button>
          </>
        )}
        <Link className="secondary" to={`/appointments/${appointment.id}`}>Open record</Link>
      </div>
    </aside>
  );
}
