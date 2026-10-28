/** Clinic clock. India has no daylight saving, so the offset is a fixed 5 hours 30 minutes. */

export const CLINIC_TIME_ZONE = "Asia/Kolkata";
const OFFSET_MS = (5 * 60 + 30) * 60 * 1000;

export function clinicIso(date: string, time: string): string {
  const [year, month, day] = date.split("-").map(Number);
  const [hour, minute] = time.split(":").map(Number);
  return new Date(Date.UTC(year, month - 1, day, hour, minute) - OFFSET_MS).toISOString();
}

export function clinicDateInput(iso: string): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: CLINIC_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(iso));
}

export function clinicTimeInput(iso: string): string {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: CLINIC_TIME_ZONE,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const hour = parts.find((part) => part.type === "hour")?.value ?? "00";
  const minute = parts.find((part) => part.type === "minute")?.value ?? "00";
  return `${hour.padStart(2, "0")}:${minute.padStart(2, "0")}`;
}

export function formatClinicDate(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: CLINIC_TIME_ZONE,
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(iso));
}

export function formatClinicTime(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: CLINIC_TIME_ZONE,
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(iso));
}

export function formatClinicDay(date: string): string {
  return formatClinicDate(clinicIso(date, "12:00"));
}

export function todayClinicDate(now = new Date()): string {
  return clinicDateInput(now.toISOString());
}

export function addClinicMinutes(date: string, time: string, minutes: number): { date: string; time: string } | null {
  const next = new Date(new Date(clinicIso(date, time)).getTime() + minutes * 60 * 1000);
  const nextDate = clinicDateInput(next.toISOString());
  if (nextDate !== date) return null;
  return { date: nextDate, time: clinicTimeInput(next.toISOString()) };
}

export function visitTimeError(startIso: string, endIso: string): string {
  if (Number.isNaN(new Date(startIso).getTime()) || Number.isNaN(new Date(endIso).getTime())) {
    return "Enter a start and end time.";
  }
  if (new Date(endIso) <= new Date(startIso)) return "The end time must be after the start time.";
  return "";
}
