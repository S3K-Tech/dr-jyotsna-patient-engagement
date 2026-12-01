import { describe, expect, it } from "vitest";
import {
  bookableGridSlots,
  clinicEndTimes,
  clinicStartTimes,
  isDuringBreak,
  isValidClinicVisit,
} from "./clinicSchedule";
import { clinicTimeError, timeOptions } from "./appointmentTime";

describe("clinic appointment times", () => {
  it("offers 8:00 AM and 10:00 AM as the only morning starts when duration fits", () => {
    expect(clinicStartTimes(30)).toContain("08:00");
    expect(clinicStartTimes(30)).toContain("10:00");
    expect(clinicStartTimes(30)).not.toContain("08:15");
    expect(clinicStartTimes(30)).not.toContain("09:00");
    expect(clinicStartTimes(30)).not.toContain("10:15");
    expect(clinicStartTimes(120)).toContain("08:00");
    expect(clinicStartTimes(120)).not.toContain("10:00");
    expect(clinicStartTimes(90)).toContain("08:00");
    expect(clinicStartTimes(90)).not.toContain("10:00");
  });

  it("offers afternoon 15-minute starts through 2:45 PM and evening through 8:45 PM", () => {
    const fifteen = clinicStartTimes(15);
    expect(fifteen).toEqual(expect.arrayContaining([
      "11:00", "11:15", "11:30", "11:45",
      "12:00", "12:15", "12:30", "12:45",
      "13:00", "13:15", "13:30", "13:45",
      "14:00", "14:15", "14:30", "14:45",
      "18:30", "18:45", "19:00", "19:15", "19:30", "19:45",
      "20:00", "20:15", "20:30", "20:45",
    ]));
    expect(fifteen).not.toContain("15:00");
    expect(fifteen).not.toContain("21:00");
    expect(fifteen).not.toContain("00:00");
    expect(fifteen).not.toContain("07:45");
  });

  it("stops starts so visits stay inside their block", () => {
    expect(clinicStartTimes(30)).toContain("20:30");
    expect(clinicStartTimes(30)).not.toContain("20:45");
    expect(clinicStartTimes(15)).toContain("20:45");
    expect(clinicStartTimes(30).filter((time) => time >= "11:00" && time < "15:00").at(-1)).toBe("14:30");
    expect(isValidClinicVisit("14:45", "15:00")).toBe(true);
    expect(isValidClinicVisit("14:45", "15:15")).toBe(false);
    expect(isValidClinicVisit("08:00", "10:00")).toBe(true);
    expect(isValidClinicVisit("08:15", "08:45")).toBe(false);
    expect(isValidClinicVisit("15:00", "15:30")).toBe(false);
    expect(isValidClinicVisit("20:45", "21:00")).toBe(true);
    expect(isValidClinicVisit("21:00", "21:15")).toBe(false);
  });

  it("treats 3:00 PM–6:30 PM as a break", () => {
    expect(isDuringBreak("15:00")).toBe(true);
    expect(isDuringBreak("16:45")).toBe(true);
    expect(isDuringBreak("18:15")).toBe(true);
    expect(isDuringBreak("18:30")).toBe(false);
    expect(clinicStartTimes(15).some(isDuringBreak)).toBe(false);
    expect(bookableGridSlots().some((slot) => slot.time === "15:00")).toBe(false);
  });

  it("keeps end times on clinic hours and preserves an existing irregular start", () => {
    expect(clinicEndTimes()).toContain("10:00");
    expect(clinicEndTimes()).toContain("11:00");
    expect(clinicEndTimes()).toContain("15:00");
    expect(clinicEndTimes()).toContain("21:00");
    expect(clinicEndTimes()).not.toContain("15:15");
    expect(clinicEndTimes()).not.toContain("00:00");
    expect(timeOptions("03:07", "appointment-start", 30)).toContain("03:07");
    expect(clinicTimeError("15:00", "", "appointment-start", 30)).toContain("clinic appointment start");
    expect(clinicTimeError("08:00", "08:00", "appointment-start", 30)).toBe("");
  });
});
