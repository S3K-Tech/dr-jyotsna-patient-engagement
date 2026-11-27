import { describe, expect, it } from "vitest";
import { appointmentEditNotice, canConfirmAppointment } from "./appointmentStatus";

describe("appointment confirmation", () => {
  it("allows confirmation only for scheduled and rescheduled visits", () => {
    expect(canConfirmAppointment("scheduled")).toBe(true);
    expect(canConfirmAppointment("rescheduled")).toBe(true);
    for (const status of ["confirmed", "cancelled", "completed", "no_show"]) {
      expect(canConfirmAppointment(status)).toBe(false);
    }
  });
});

describe("appointment edit notice", () => {
  const before = { start_time: "2026-12-01T03:30:00Z" };

  it("says rescheduled only after the saved visit moved and the API returned that status", () => {
    expect(
      appointmentEditNotice(before, {
        start_time: "2026-12-01T08:30:00Z",
        status: "rescheduled",
      }),
    ).toBe("Appointment rescheduled successfully.");
  });

  it("does not claim a reschedule when only notes were saved", () => {
    expect(appointmentEditNotice(before, { ...before, status: "scheduled" })).toBe("Appointment saved.");
    expect(appointmentEditNotice(before, { ...before, status: "confirmed" })).toBe("Appointment saved.");
  });

  it("does not claim a reschedule when the time moved but the API kept another status", () => {
    expect(
      appointmentEditNotice(before, {
        start_time: "2026-12-01T08:30:00Z",
        status: "cancelled",
      }),
    ).toBe("Appointment saved.");
  });
});
