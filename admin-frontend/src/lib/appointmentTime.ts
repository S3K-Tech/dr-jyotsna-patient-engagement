import { clinicEndTimes, clinicStartTimes, isValidClinicVisit } from "./clinicSchedule";

/** Visit times the receptionist can choose. Existing off-grid times stay selectable until changed. */

export const SLOT_MINUTES = 15;

export type TimeOptionKind = "any" | "appointment-start" | "appointment-end";

export function isQuarterHour(value: string): boolean {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(value);
  if (!match) return false;
  return Number(match[2]) % SLOT_MINUTES === 0;
}

export function quarterHourTimes(): string[] {
  const times: string[] = [];
  for (let hour = 0; hour < 24; hour += 1) {
    for (let minute = 0; minute < 60; minute += SLOT_MINUTES) {
      times.push(`${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`);
    }
  }
  return times;
}

/** Include a stored irregular time so opening the form does not move that visit. */
export function timeOptions(
  current = "",
  kind: TimeOptionKind = "any",
  durationMinutes = SLOT_MINUTES,
): string[] {
  const options =
    kind === "appointment-start"
      ? clinicStartTimes(durationMinutes)
      : kind === "appointment-end"
        ? clinicEndTimes()
        : quarterHourTimes();
  if (current && !options.includes(current)) return [...options, current].sort();
  return options;
}

export function formatQuarterLabel(value: string): string {
  const [hourText, minute] = value.split(":");
  const hour = Number(hourText);
  if (!minute || Number.isNaN(hour)) return value;
  const suffix = hour < 12 ? "AM" : "PM";
  const hour12 = hour % 12 || 12;
  return `${hour12}:${minute} ${suffix}`;
}

export function hourAxisLabel(hour: number): string {
  const suffix = hour < 12 ? "AM" : "PM";
  const hour12 = hour % 12 || 12;
  return `${hour12} ${suffix}`;
}

export function minutesToHm(minutes: number): string {
  const clamped = Math.min(Math.max(Math.floor(minutes), 0), 23 * 60 + 59);
  const hour = Math.floor(clamped / 60);
  const minute = clamped % 60;
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

export function snapDuration(minutes: number): number {
  if (!Number.isFinite(minutes) || minutes <= 0) return SLOT_MINUTES;
  return Math.ceil(minutes / SLOT_MINUTES) * SLOT_MINUTES;
}

export function quarterHourError(value: string, original = ""): string {
  if (!value || isQuarterHour(value) || value === original) return "";
  return "Choose a 15-minute interval.";
}

export function clinicTimeError(
  value: string,
  original = "",
  kind: TimeOptionKind = "any",
  durationMinutes = SLOT_MINUTES,
): string {
  const interval = quarterHourError(value, original);
  if (interval) return interval;
  if (!value || value === original || kind === "any") return "";
  const allowed = timeOptions("", kind, durationMinutes);
  if (allowed.includes(value)) return "";
  return kind === "appointment-start"
    ? "Choose a clinic appointment start time."
    : "Choose a clinic appointment end time.";
}

export function clinicVisitRangeError(start: string, end: string, originalStart = "", originalEnd = ""): string {
  if (!start || !end) return "";
  if (start === originalStart && end === originalEnd) return "";
  if (isValidClinicVisit(start, end)) return "";
  return "That time is outside clinic appointment hours.";
}
