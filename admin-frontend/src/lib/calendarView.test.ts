import { describe, expect, it } from "vitest";
import { addDays, periodLabel, shiftAnchor, startOfWeek, visibleDays, visibleRange } from "./calendarView";
import { clinicDateInput, clinicIso, clinicTimeInput, visitTimeError } from "./clinicTime";

describe("clinic time", () => {
  it("stores 09:00 India time as 03:30 UTC and reads it back", () => {
    const iso = clinicIso("2026-11-16", "09:00");
    expect(iso).toBe("2026-11-16T03:30:00.000Z");
    expect(clinicDateInput(iso)).toBe("2026-11-16");
    expect(clinicTimeInput(iso)).toBe("09:00");
  });

  it("rejects an end time that is not after the start", () => {
    expect(visitTimeError("2026-11-16T03:30:00.000Z", "2026-11-16T03:30:00.000Z")).toBe(
      "The end time must be after the start time.",
    );
    expect(visitTimeError("2026-11-16T03:30:00.000Z", "2026-11-16T04:30:00.000Z")).toBe("");
  });
});

describe("calendar navigation", () => {
  const wednesday = "2026-10-28";

  it("defaults a week to Monday through Sunday and moves by a week or a day", () => {
    expect(startOfWeek(wednesday)).toBe("2026-10-26");
    expect(visibleDays(wednesday, "week")).toEqual([
      "2026-10-26",
      "2026-10-27",
      "2026-10-28",
      "2026-10-29",
      "2026-10-30",
      "2026-10-31",
      "2026-11-01",
    ]);
    expect(shiftAnchor(wednesday, "week", 1)).toBe("2026-11-04");
    expect(shiftAnchor(wednesday, "week", -1)).toBe("2026-10-21");
    expect(shiftAnchor(wednesday, "day", 1)).toBe("2026-10-29");
    expect(shiftAnchor(wednesday, "day", -1)).toBe("2026-10-27");
    expect(addDays("2026-10-31", 1)).toBe("2026-11-01");
  });

  it("moves a month and covers the visible grid in India time", () => {
    expect(shiftAnchor(wednesday, "month", 1).startsWith("2026-11-")).toBe(true);
    expect(shiftAnchor(wednesday, "month", -1).startsWith("2026-09-")).toBe(true);
    const range = visibleRange(wednesday, "week");
    expect(range.start).toBe("2026-10-25T18:30:00.000Z");
    expect(range.end).toBe("2026-11-01T18:30:00.000Z");
    expect(periodLabel(wednesday, "week")).toContain("2026");
    expect(visibleDays(wednesday, "month")).toHaveLength(42);
  });
});
