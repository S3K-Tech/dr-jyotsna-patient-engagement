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

export function periodLabel(anchor: string, mode: CalendarMode): string {
  const days = visibleDays(anchor, mode);
  if (mode === "day") return formatClinicDate(clinicIso(anchor, "12:00"));
  if (mode === "week") {
    return `${formatClinicDate(clinicIso(days[0], "12:00"))} – ${formatClinicDate(clinicIso(days[6], "12:00"))}`;
  }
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
