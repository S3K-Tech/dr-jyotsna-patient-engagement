import { describe, expect, it } from "vitest";
import { formatQuarterLabel, isQuarterHour, quarterHourTimes, timeOptions } from "./appointmentTime";

describe("15-minute appointment times", () => {
  it("offers quarter hours and keeps a stored irregular time available", () => {
    const times = quarterHourTimes();
    expect(times).toContain("12:00");
    expect(times).toContain("12:15");
    expect(times).toContain("12:30");
    expect(times).toContain("12:45");
    expect(times).toContain("13:00");
    expect(times).not.toContain("13:03");
    expect(times).not.toContain("13:37");
    expect(times.every(isQuarterHour)).toBe(true);
    expect(formatQuarterLabel("12:00")).toBe("12:00 PM");
    expect(formatQuarterLabel("12:15")).toBe("12:15 PM");
    expect(formatQuarterLabel("13:00")).toBe("1:00 PM");

    const preserved = timeOptions("13:07");
    expect(preserved).toContain("13:07");
    expect(preserved.filter((time) => !isQuarterHour(time))).toEqual(["13:07"]);
  });

  it("limits appointment starts to clinic hours for the visit duration", () => {
    const starts = timeOptions("", "appointment-start", 15);
    expect(starts).toContain("11:00");
    expect(starts).toContain("18:30");
    expect(starts).toContain("20:45");
    expect(starts).not.toContain("00:00");
    expect(starts).not.toContain("15:00");
    expect(starts).not.toContain("21:00");
    expect(timeOptions("", "appointment-end")).toContain("21:00");
    expect(starts).toContain("08:00");
    expect(starts).toContain("10:00");
    expect(timeOptions("", "appointment-start", 30)).not.toContain("20:45");
    expect(timeOptions("", "appointment-start", 30)).toContain("20:30");
  });
});
