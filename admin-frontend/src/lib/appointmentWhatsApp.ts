import type { Appointment, AppointmentNotification } from "../types";

/** The confirmation recorded when the visit is created. A later confirm event is the fallback. */
export function whatsappConfirmation(
  appointment: Pick<Appointment, "notifications">,
): AppointmentNotification | undefined {
  const items = appointment.notifications ?? [];
  return items.find((item) => item.event === "booked") ?? items.find((item) => item.event === "confirmed");
}

export function whatsappConfirmationSummary(notice: AppointmentNotification | undefined): string {
  if (!notice) return "Not recorded";
  const dry = notice.whatsapp_message_id?.startsWith("dry-run:") ? " (dry run)" : "";
  return `${notice.status}${dry}`;
}
