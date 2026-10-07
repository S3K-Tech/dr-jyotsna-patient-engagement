import { APPOINTMENT_STATUS_LABELS } from "../types";

export function AppointmentStatus({ value }: { value: string }) {
  const tone =
    value === "completed" || value === "confirmed"
      ? "bg-emerald-100 text-emerald-900"
      : value === "cancelled" || value === "no_show"
        ? "bg-rose-100 text-rose-900"
        : "bg-amber-100 text-amber-950";
  const label = APPOINTMENT_STATUS_LABELS[value] ?? value.replaceAll("_", " ");
  return <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${tone}`}>{label}</span>;
}
