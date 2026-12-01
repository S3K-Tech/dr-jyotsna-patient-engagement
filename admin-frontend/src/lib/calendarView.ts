import { clinicDateInput, clinicIso, formatClinicDate } from "./clinicTime";

export type CalendarMode = "day" | "week" | "month";

export function addDays(date: string, amount: number): string {
  const [year, month, day] = date.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day + amount)).toISOString().slice(0, 10);
}

export function startOfWeek(date: string): string {
  const [year, month, day] = date.split("-").map(Number);
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay();
  const delta = weekday === 0 ? -6 : 1 - weekday;
  return addDays(date, delta);
}

export function visibleDays(anchor: string, mode: CalendarMode): string[] {
  if (mode === "day") return [anchor];
  if (mode === "week") {
    const start = startOfWeek(anchor);
    return Array.from({ length: 7 }, (_, index) => addDays(start, index));
  }
  const first = `${anchor.slice(0, 7)}-01`;
  const gridStart = startOfWeek(first);
  return Array.from({ length: 42 }, (_, index) => addDays(gridStart, index));
}

export function shiftAnchor(anchor: string, mode: CalendarMode, direction: -1 | 1): string {
  if (mode === "day") return addDays(anchor, direction);
  if (mode === "week") return addDays(anchor, direction * 7);
  const [year, month, day] = anchor.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1 + direction, day)).toISOString().slice(0, 10);
}

export function visibleRange(anchor: string, mode: CalendarMode): { start: string; end: string } {
  const days = visibleDays(anchor, mode);
  return {
    start: clinicIso(days[0], "00:00"),
    end: clinicIso(addDays(days[days.length - 1], 1), "00:00"),
  };
}

function clinicParts(date: string, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormatPart[] {
  return new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", ...options }).formatToParts(
    new Date(clinicIso(date, "12:00")),
  );
}

function part(parts: Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): string {
  return parts.find((item) => item.type === type)?.value ?? "";
}

export function dayHeading(date: string): { weekday: string; day: string; month: string; year: string } {
  const parts = clinicParts(date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  return {
    weekday: part(parts, "weekday").replace(".", "").slice(0, 3).toUpperCase(),
    day: part(parts, "day"),
    month: part(parts, "month"),
    year: part(parts, "year"),
  };
}

/** 0 = Sunday … 6 = Saturday, on the clinic calendar date. */
export function clinicWeekday(date: string): number {
  const [year, month, day] = date.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day)).getUTCDay();
}

export function weekRangeLabel(start: string, end: string): string {
  const left = dayHeading(start);
  const right = dayHeading(end);
  if (left.year !== right.year) return `${left.month} ${left.day}, ${left.year} – ${right.month} ${right.day}, ${right.year}`;
  if (left.month !== right.month) return `${left.month} ${left.day} – ${right.month} ${right.day}, ${right.year}`;
  return `${left.month} ${left.day} – ${right.day}, ${right.year}`;
}

export function periodLabel(anchor: string, mode: CalendarMode): string {
  const days = visibleDays(anchor, mode);
  if (mode === "day") return formatClinicDate(clinicIso(anchor, "12:00"));
  if (mode === "week") return weekRangeLabel(days[0], days[days.length - 1]);
  return new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", month: "long", year: "numeric" }).format(
    new Date(clinicIso(`${anchor.slice(0, 7)}-01`, "12:00")),
  );
}

export function onClinicDay<T extends { start_time: string }>(items: T[], day: string): T[] {
  return items
    .filter((item) => clinicDateInput(item.start_time) === day)
    .sort((left, right) => left.start_time.localeCompare(right.start_time));
}

export function blockCoversDay(block: { start_time: string; end_time: string }, day: string): boolean {
  const start = new Date(clinicIso(day, "00:00")).getTime();
  const end = new Date(clinicIso(addDays(day, 1), "00:00")).getTime();
  return new Date(block.start_time).getTime() < end && new Date(block.end_time).getTime() > start;
}
