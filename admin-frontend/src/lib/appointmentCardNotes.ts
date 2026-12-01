export function cardNotes(appointment: { appointment_type: string; notes?: string | null }, roomy: boolean): string {
  const notes = (appointment.notes || "").trim();
  if (!notes) return "";
  if (appointment.appointment_type === "surgery" || roomy) return notes;
  return "";
}
