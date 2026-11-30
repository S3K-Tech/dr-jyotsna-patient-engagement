import { describe, expect, it } from "vitest";
import type { Appointment } from "../types";
import { entriesOnDay, formerStartTimes, visitEntries } from "./appointmentCalendarEntries";

const visit: Appointment = {
  id: "appointment-1",
  patient_id: "patient-1",
  patient_name: "Meera Shah",
  patient_phone: "+919876543211",
  appointment_type: "ent_consultation",
  start_time: "2026-10-28T04:30:00.000Z",
  end_time: "2026-10-28T05:00:00.000Z",
  status: "rescheduled",
  notes: "",
  calendar_event_id: null,
  created_at: "2026-10-20T00:00:00.000Z",
  updated_at: "2026-10-27T00:00:00.000Z",
  notifications: [
    {
      id: "notice-1",
      event: "rescheduled",
      status: "Sent",
      sent_at: "2026-10-27T00:00:00.000Z",
      error_message: null,
      whatsapp_message_id: null,
      previous_start: "2026-10-28T03:30:00.000Z",
      new_start: "2026-10-28T04:30:00.000Z",
    },
  ],
};

describe("calendar entries", () => {
  it("keeps a rescheduled visit at its new time and the old time as cancelled", () => {
    const entries = visitEntries([visit], true);
    expect(entries).toHaveLength(2);
    expect(entries[0]).toMatchObject({ formerSlot: false, cancelled: false, startTime: visit.start_time });
    expect(entries[1]).toMatchObject({ formerSlot: true, cancelled: true, startTime: "2026-10-28T03:30:00.000Z" });
    expect(formerStartTimes(visit)).toEqual(["2026-10-28T03:30:00.000Z"]);
    expect(entriesOnDay(entries, "2026-10-28").map((entry) => entry.startTime)).toEqual([
      "2026-10-28T03:30:00.000Z",
      visit.start_time,
    ]);
  });

  it("drops cancelled visits and former times when they are hidden", () => {
    const cancelled: Appointment = { ...visit, id: "appointment-2", status: "cancelled", notifications: [] };
    const entries = visitEntries([visit, cancelled], false);
    expect(entries.map((entry) => entry.appointment.id)).toEqual(["appointment-1"]);
    expect(entries.every((entry) => !entry.cancelled)).toBe(true);
  });
});
