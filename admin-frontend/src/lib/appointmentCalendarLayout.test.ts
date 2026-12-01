import { describe, expect, it } from "vitest";
import type { Appointment } from "../types";
import { visitEntries } from "./appointmentCalendarEntries";
import { DEFAULT_GRID_END, HOUR_HEIGHT, entrySpan, eventBox, gridWindow, hourMarks, scrollFocusMinute } from "./appointmentCalendarLayout";

const visit: Appointment = {
  id: "appointment-1",
  patient_id: "patient-1",
  patient_name: "Meera Shah",
  patient_phone: "+919876543211",
  appointment_type: "ent_consultation",
  start_time: "2026-10-28T03:30:00.000Z",
  end_time: "2026-10-28T04:30:00.000Z",
  status: "scheduled",
  notes: "",
  calendar_event_id: null,
  created_at: "2026-10-28T00:00:00.000Z",
  updated_at: "2026-10-28T00:00:00.000Z",
};

describe("calendar time alignment", () => {
  it("places a 9:00–10:00 India visit on the 9 AM line", () => {
    const span = entrySpan(visitEntries([visit], true)[0]);
    const window = gridWindow([span]);
    const box = eventBox(span, window.start);
    expect(span).toEqual({ start: 9 * 60, end: 10 * 60 });
    expect(window.start).toBe(8 * 60);
    expect(box.top).toBe(HOUR_HEIGHT);
    expect(box.height).toBe(HOUR_HEIGHT);
  });

  it("does not move an irregular stored time onto a quarter hour", () => {
    const irregular: Appointment = {
      ...visit,
      start_time: "2026-10-28T04:33:00.000Z",
      end_time: "2026-10-28T05:10:00.000Z",
    };
    const span = entrySpan(visitEntries([irregular], true)[0]);
    expect(span).toEqual({ start: 10 * 60 + 3, end: 10 * 60 + 40 });
  });

  it("lands on clinic hours without dropping an early visit from the grid", () => {
    const early = gridWindow([{ start: 30, end: 90 }]);
    expect(early.start).toBe(0);
    expect(scrollFocusMinute(early.start, early.end, null)).toBe(8 * 60);
    expect(scrollFocusMinute(8 * 60, 22 * 60, 15 * 60 + 10)).toBe(14 * 60 + 10);
  });

  it("keeps a 9 PM closing label so 8:45 PM still sits on the evening grid", () => {
    expect(DEFAULT_GRID_END).toBe(21 * 60);
    expect(hourMarks(8 * 60, DEFAULT_GRID_END)).toContain(21);
    expect(hourMarks(8 * 60, DEFAULT_GRID_END).at(-1)).toBe(21);
  });
});
