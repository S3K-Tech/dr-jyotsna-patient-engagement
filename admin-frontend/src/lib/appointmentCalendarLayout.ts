import type { VisitEntry } from "./appointmentCalendarEntries";
import { SLOT_MINUTES, minutesToHm } from "./appointmentTime";
import { clinicIso, clinicTimeInput } from "./clinicTime";
import { addDays } from "./calendarView";

/** Compact enough that clinic hours fit a laptop while a 15-minute visit stays one line. */
export const HOUR_HEIGHT = 72;
export const DEFAULT_GRID_START = 8 * 60;
export const DEFAULT_GRID_END = 21 * 60;

export function clinicMinutes(iso: string): number {
  const [hour, minute] = clinicTimeInput(iso).split(":").map(Number);
  if (Number.isNaN(hour) || Number.isNaN(minute)) return 0;
  return hour * 60 + minute;
}

export type MinuteSpan = { start: number; end: number };

export function entrySpan(entry: VisitEntry): MinuteSpan {
  const start = clinicMinutes(entry.startTime);
  if (entry.formerSlot) {
    const duration = clinicMinutes(entry.appointment.end_time) - clinicMinutes(entry.appointment.start_time);
    return { start, end: start + Math.max(duration, SLOT_MINUTES) };
  }
  const end = clinicMinutes(entry.appointment.end_time);
  return { start, end: end > start ? end : start + SLOT_MINUTES };
}

/**
 * Minute the time grid should open on. Appointments outside the default
 * window stay in the grid; this only chooses the initial scroll position.
 * There is no configurable clinic timetable, so 8:00 is the landing hour.
 * When the current time is on screen, land about an hour before it.
 */
export function scrollFocusMinute(gridStart: number, gridEnd: number, nowMinute: number | null): number {
  const latest = Math.max(gridStart, gridEnd - 60);
  const open = Math.min(Math.max(gridStart, DEFAULT_GRID_START), latest);
  if (nowMinute == null || nowMinute < gridStart || nowMinute >= gridEnd) return open;
  return Math.min(Math.max(gridStart, Math.max(open, nowMinute - 60)), latest);
}

export function gridWindow(spans: MinuteSpan[]): { start: number; end: number } {
  let start = DEFAULT_GRID_START;
  let end = DEFAULT_GRID_END;
  for (const span of spans) {
    start = Math.min(start, Math.floor(span.start / 60) * 60);
    end = Math.max(end, Math.ceil(span.end / 60) * 60);
  }
  start = Math.max(0, start);
  end = Math.min(24 * 60, Math.max(end, start + 60));
  return { start, end };
}

export function eventBox(span: MinuteSpan, gridStart: number): { top: number; height: number } {
  const top = ((span.start - gridStart) / 60) * HOUR_HEIGHT;
  const height = Math.max(((span.end - span.start) / 60) * HOUR_HEIGHT, HOUR_HEIGHT / 4);
  return { top, height };
}

export function hourMarks(gridStart: number, gridEnd: number): number[] {
  const hours: number[] = [];
  for (let minute = gridStart; minute < gridEnd; minute += 60) hours.push(minute / 60);
  if (gridEnd % 60 === 0 && hours[hours.length - 1] !== gridEnd / 60) hours.push(gridEnd / 60);
  return hours;
}

export function slotMarks(gridStart: number, gridEnd: number): string[] {
  const marks: string[] = [];
  for (let minute = gridStart; minute < gridEnd; minute += SLOT_MINUTES) marks.push(minutesToHm(minute));
  return marks;
}

export function blockBox(
  day: string,
  block: { start_time: string; end_time: string },
  gridStart: number,
  gridEnd: number,
): { top: number; height: number } | null {
  const dayStart = new Date(clinicIso(day, minutesToHm(gridStart))).getTime();
  const dayEnd =
    gridEnd >= 24 * 60
      ? new Date(clinicIso(addDays(day, 1), "00:00")).getTime()
      : new Date(clinicIso(day, minutesToHm(gridEnd))).getTime();
  const start = Math.max(new Date(block.start_time).getTime(), dayStart);
  const end = Math.min(new Date(block.end_time).getTime(), dayEnd);
  if (!(end > start)) return null;
  const startMinute = gridStart + (start - dayStart) / 60000;
  const endMinute = gridStart + (end - dayStart) / 60000;
  return eventBox({ start: startMinute, end: endMinute }, gridStart);
}

export type PlacedVisit = { entry: VisitEntry; column: number; columnCount: number; span: MinuteSpan };

export function placeEntries(entries: VisitEntry[]): PlacedVisit[] {
  const items = entries
    .map((entry) => ({ entry, span: entrySpan(entry) }))
    .sort((left, right) => left.span.start - right.span.start || left.span.end - right.span.end || left.entry.key.localeCompare(right.entry.key));
  const placed: PlacedVisit[] = [];
  let cluster: typeof items = [];
  let clusterEnd = -1;

  function flush() {
    const columnEnds: number[] = [];
    const assigned: Array<{ item: (typeof items)[number]; column: number }> = [];
    for (const item of cluster) {
      let column = columnEnds.findIndex((end) => end <= item.span.start);
      if (column < 0) {
        column = columnEnds.length;
        columnEnds.push(item.span.end);
      } else {
        columnEnds[column] = item.span.end;
      }
      assigned.push({ item, column });
    }
    for (const { item, column } of assigned) {
      placed.push({ entry: item.entry, column, columnCount: columnEnds.length, span: item.span });
    }
  }

  for (const item of items) {
    if (cluster.length > 0 && item.span.start >= clusterEnd) {
      flush();
      cluster = [];
      clusterEnd = -1;
    }
    cluster.push(item);
    clusterEnd = Math.max(clusterEnd, item.span.end);
  }
  if (cluster.length > 0) flush();
  return placed;
}
