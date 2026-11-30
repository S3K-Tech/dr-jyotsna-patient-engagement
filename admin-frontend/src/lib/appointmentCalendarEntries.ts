import { clinicDateInput } from "./clinicTime";
import type { Appointment } from "../types";

/** A calendar or list row. A former slot is the vacated time of a rescheduled visit. */
export type VisitEntry = {
  key: string;
  appointment: Appointment;
  startTime: string;
  cancelled: boolean;
  formerSlot: boolean;
};

export function isCancelledStatus(status: string) {
  return status === "cancelled";
}

function instant(value: string) {
  const parsed = new Date(value).getTime();
  return Number.isNaN(parsed) ? 0 : parsed;
}

function sameInstant(left: string, right: string) {
  return instant(left) === instant(right);
}

/** Previous start times recorded when this visit was moved. The current time is excluded. */
export function formerStartTimes(appointment: Appointment): string[] {
  const seen = new Set<number>();
  const times: string[] = [];
  for (const notice of appointment.notifications ?? []) {
    if (notice.event !== "rescheduled" || !notice.previous_start) continue;
    if (sameInstant(notice.previous_start, appointment.start_time)) continue;
    const key = instant(notice.previous_start);
    if (seen.has(key)) continue;
    seen.add(key);
    times.push(notice.previous_start);
  }
  return times;
}

export function visitEntries(items: Appointment[], includeCancelled: boolean): VisitEntry[] {
  const entries: VisitEntry[] = [];
  for (const appointment of items) {
    const cancelled = isCancelledStatus(appointment.status);
    if (!cancelled || includeCancelled) {
      entries.push({
        key: appointment.id,
        appointment,
        startTime: appointment.start_time,
        cancelled,
        formerSlot: false,
      });
    }
    if (!includeCancelled) continue;
    for (const startTime of formerStartTimes(appointment)) {
      entries.push({
        key: `${appointment.id}:former:${instant(startTime)}`,
        appointment,
        startTime,
        cancelled: true,
        formerSlot: true,
      });
    }
  }
  return entries;
}

export function entriesOnDay(entries: VisitEntry[], day: string): VisitEntry[] {
  return entries
    .filter((entry) => clinicDateInput(entry.startTime) === day)
    .sort((left, right) => instant(left.startTime) - instant(right.startTime) || left.key.localeCompare(right.key));
}

export function sortVisitEntries(entries: VisitEntry[], direction: "asc" | "desc"): VisitEntry[] {
  return [...entries].sort((left, right) => {
    const order = instant(left.startTime) - instant(right.startTime) || left.key.localeCompare(right.key);
    return direction === "asc" ? order : -order;
  });
}
