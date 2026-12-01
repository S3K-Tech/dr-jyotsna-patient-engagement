const SLOT_MINUTES = 15;

export const TWO_HOUR_START = 8 * 60;
export const TWO_HOUR_END = 10 * 60;
export const ONE_HOUR_START = 10 * 60;
export const ONE_HOUR_END = 11 * 60;
export const AFTERNOON_START = 11 * 60;
export const BREAK_START = 15 * 60;
export const EVENING_START = 18 * 60 + 30;
export const CLINIC_CLOSE = 21 * 60;

function snapDuration(minutes: number): number {
  if (!Number.isFinite(minutes) || minutes <= 0) return SLOT_MINUTES;
  return Math.ceil(minutes / SLOT_MINUTES) * SLOT_MINUTES;
}

export function minutesToHm(minutes: number): string {
  const clamped = Math.min(Math.max(Math.floor(minutes), 0), 23 * 60 + 59);
  const hour = Math.floor(clamped / 60);
  const minute = clamped % 60;
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

export function parseHm(value: string): number | null {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(value);
  if (!match) return null;
  return Number(match[1]) * 60 + Number(match[2]);
}

const BLOCKS: Array<{ start: number; end: number; starts: number[] }> = [
  { start: TWO_HOUR_START, end: TWO_HOUR_END, starts: [TWO_HOUR_START] },
  { start: ONE_HOUR_START, end: ONE_HOUR_END, starts: [ONE_HOUR_START] },
  {
    start: AFTERNOON_START,
    end: BREAK_START,
    starts: rangeStarts(AFTERNOON_START, BREAK_START),
  },
  {
    start: EVENING_START,
    end: CLINIC_CLOSE,
    starts: rangeStarts(EVENING_START, CLINIC_CLOSE),
  },
];

function rangeStarts(from: number, until: number): number[] {
  const times: number[] = [];
  for (let minute = from; minute < until; minute += SLOT_MINUTES) times.push(minute);
  return times;
}

export function clinicStartTimes(durationMinutes: number): string[] {
  const duration = snapDuration(durationMinutes);
  const times: string[] = [];
  for (const block of BLOCKS) {
    for (const start of block.starts) {
      if (start + duration <= block.end) times.push(minutesToHm(start));
    }
  }
  return times;
}

export function clinicEndTimes(): string[] {
  const times = new Set<string>();
  for (const block of BLOCKS) {
    for (let minute = block.start + SLOT_MINUTES; minute <= block.end; minute += SLOT_MINUTES) {
      times.add(minutesToHm(minute));
    }
  }
  return [...times].sort();
}

export function isClinicStartTime(value: string, durationMinutes: number): boolean {
  return clinicStartTimes(durationMinutes).includes(value);
}

export function isClinicEndTime(value: string): boolean {
  return clinicEndTimes().includes(value);
}

export function isDuringBreak(value: string): boolean {
  const minutes = parseHm(value);
  if (minutes == null) return false;
  return minutes >= BREAK_START && minutes < EVENING_START;
}

export function isValidClinicVisit(start: string, end: string): boolean {
  const startMinute = parseHm(start);
  const endMinute = parseHm(end);
  if (startMinute == null || endMinute == null || endMinute <= startMinute) return false;
  return BLOCKS.some((block) => block.starts.includes(startMinute) && endMinute <= block.end);
}

export type BookableGridSlot = { time: string; minute: number; heightMinutes: number };

/** Clickable calendar regions. 8–10 and 10–11 are single slots. */
export function bookableGridSlots(): BookableGridSlot[] {
  return [
    { time: minutesToHm(TWO_HOUR_START), minute: TWO_HOUR_START, heightMinutes: TWO_HOUR_END - TWO_HOUR_START },
    { time: minutesToHm(ONE_HOUR_START), minute: ONE_HOUR_START, heightMinutes: ONE_HOUR_END - ONE_HOUR_START },
    ...rangeStarts(AFTERNOON_START, BREAK_START).map((minute) => ({
      time: minutesToHm(minute),
      minute,
      heightMinutes: SLOT_MINUTES,
    })),
    ...rangeStarts(EVENING_START, CLINIC_CLOSE).map((minute) => ({
      time: minutesToHm(minute),
      minute,
      heightMinutes: SLOT_MINUTES,
    })),
  ];
}
