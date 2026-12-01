import { Link } from "react-router-dom";
import { canConfirmAppointment } from "../lib/appointmentStatus";
import { whatsappConfirmation, whatsappConfirmationSummary, whatsappFeedbackSummary } from "../lib/appointmentWhatsApp";
import { AppointmentStatus } from "./AppointmentStatus";
import { typeSwatchClass } from "../lib/appointmentAppearance";
import { clinicLocationLabel, appointmentClinicLane } from "../lib/clinicLocations";
import {
  APPOINTMENT_NOTIFICATION_LABELS,
  appointmentTypeLabel,
  formatVisitDate,
  formatVisitTime,
  type Appointment,
} from "../types";

export function AppointmentPanel({
  appointment,
  error,
  pending,
  onClose,
  onConfirm,
  onReschedule,
  onComplete,
  onCancel,
  allowConfirm = true,
  allowEdit = true,
  allowCancel = true,
}: {
  appointment: Appointment;
  error: string;
  pending: string | null;
  onClose: () => void;
  onConfirm: () => void;
  onReschedule: () => void;
  onComplete: () => void;
  onCancel: () => void;
  allowConfirm?: boolean;
  allowEdit?: boolean;
  allowCancel?: boolean;
}) {
  const canChange = appointment.status !== "cancelled" && appointment.status !== "completed";
  const canConfirm = canConfirmAppointment(appointment.status);
  const confirmation = whatsappConfirmation(appointment);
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
          <dt className="text-ink/60">Location</dt>
          <dd>{clinicLocationLabel(appointmentClinicLane(appointment))}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Appointment</dt>
          <dd className="flex items-center gap-2">
            <span className={`inline-block h-2.5 w-2.5 rounded-sm border ${typeSwatchClass(appointment.appointment_type, appointment.status === "cancelled")}`} />
            {appointmentTypeLabel(appointment.appointment_type, appointment.custom_type_name)}
          </dd>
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
        <div>
          <dt className="text-ink/60">WhatsApp confirmation</dt>
          <dd>
            {whatsappConfirmationSummary(confirmation)}
            {confirmation?.error_message && <p className="text-clay">{confirmation.error_message}</p>}
          </dd>
        </div>
        <div>
          <dt className="text-ink/60">WhatsApp updates</dt>
          <dd>
            {(appointment.notifications || []).length === 0 && "No appointment update has been recorded."}
            {(appointment.notifications || []).map((item) => (
              <p key={item.id}>
                {APPOINTMENT_NOTIFICATION_LABELS[item.event] || item.event}: {item.status}
                {item.whatsapp_message_id?.startsWith("dry-run:") ? " (dry run)" : ""}
              </p>
            ))}
          </dd>
        </div>
        <div>
          <dt className="text-ink/60">Feedback request</dt>
          <dd>
            {whatsappFeedbackSummary(appointment.feedback)}
            {appointment.feedback?.error_message && <p className="text-clay">{appointment.feedback.error_message}</p>}
          </dd>
        </div>
      </dl>
      <div className="mt-5 flex flex-wrap gap-2">
        {canConfirm && allowConfirm && (
          <button type="button" className="primary" onClick={onConfirm} disabled={pending !== null} aria-busy={pending === "confirm"}>
            {pending === "confirm" ? "Confirming…" : "Confirm appointment"}
          </button>
        )}
        {canChange && allowEdit && (
          <>
            <button type="button" className="secondary" onClick={onReschedule} disabled={pending !== null}>Reschedule</button>
            <button type="button" className="secondary" onClick={onComplete} disabled={pending !== null}>
              {pending === "complete" ? "Saving…" : "Mark completed"}
            </button>
          </>
        )}
        {canChange && allowCancel && (
          <button type="button" className="secondary" onClick={onCancel} disabled={pending !== null}>
            {pending === "cancel" ? "Cancelling…" : "Cancel visit"}
          </button>
        )}
        <Link className="secondary" to={`/appointments/${appointment.id}`}>Open record</Link>
      </div>
    </aside>
  );
}
