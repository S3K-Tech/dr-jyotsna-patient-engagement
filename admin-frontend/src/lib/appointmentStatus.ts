/** Scheduled and rescheduled visits can be confirmed. Closed visits cannot. */
export function canConfirmAppointment(status: string) {
  return status === "scheduled" || status === "rescheduled";
}

/** Success copy after a saved edit. A start-time change is a reschedule only when the API says so. */
export function appointmentEditNotice(
  before: { start_time: string },
  saved: { start_time: string; status: string },
) {
  if (saved.start_time !== before.start_time && saved.status === "rescheduled") {
    return "Appointment rescheduled successfully.";
  }
  return "Appointment saved.";
}
