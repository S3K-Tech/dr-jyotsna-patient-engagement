import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { ConsultationRequest } from "../lib/consultationRequest";
import { AppointmentCalendar } from "./AppointmentCalendar";
import { AppointmentForm } from "./AppointmentForm";
import { AppointmentPanel } from "./AppointmentPanel";
import { RequestDetailView } from "../pages/ConsultationRequestDetailPage";
import type { Appointment, ScheduleBlock } from "../types";

function text(node: ReactElement) {
  return renderToStaticMarkup(node);
}

const visit: Appointment = {
  id: "appointment-1",
  patient_id: "patient-1",
  patient_name: "Meera Shah",
  patient_phone: "+919876543211",
  appointment_type: "ent_consultation",
  start_time: "2026-10-28T03:30:00.000Z",
  end_time: "2026-10-28T04:30:00.000Z",
  status: "scheduled",
  notes: "Bring reports",
  calendar_event_id: null,
  created_at: "2026-10-28T00:00:00.000Z",
  updated_at: "2026-10-28T00:00:00.000Z",
};

const closure: ScheduleBlock = {
  id: "block-1",
  kind: "closure",
  start_time: "2026-10-29T18:30:00.000Z",
  end_time: "2026-10-30T18:30:00.000Z",
  reason: "Festival",
};

describe("appointment calendar", () => {
  it("shows week navigation, the visit, and a closure", () => {
    const html = text(
      <AppointmentCalendar
        mode="week"
        anchor="2026-10-28"
        appointments={[visit]}
        blocks={[closure]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
        onRemoveBlock={() => {}}
      />,
    );
    expect(html).toContain("Today");
    expect(html).toContain('aria-pressed="true"');
    expect(html).toContain("Week");
    expect(html).toContain("Meera Shah");
    expect(html).toContain("ENT consultation");
    expect(html).toContain("Closed");
    expect(html).toContain("Festival");
    expect(html).toContain("Asia/Kolkata");
  });

  it("mutes a cancelled visit and leaves a rescheduled visit on its new time", () => {
    const html = text(
      <AppointmentCalendar
        mode="week"
        anchor="2026-10-28"
        appointments={[
          { ...visit, id: "cancelled-1", patient_name: "Cancelled Patient", status: "cancelled" },
          {
            ...visit,
            id: "moved-1",
            patient_name: "Moved Patient",
            status: "rescheduled",
            start_time: "2026-10-28T05:00:00.000Z",
            end_time: "2026-10-28T06:00:00.000Z",
            notifications: [
              {
                id: "notice-1",
                event: "rescheduled",
                status: "Sent",
                sent_at: "2026-10-27T00:00:00.000Z",
                error_message: null,
                whatsapp_message_id: null,
                previous_start: "2026-10-28T04:00:00.000Z",
                new_start: "2026-10-28T05:00:00.000Z",
              },
            ],
          },
          { ...visit, id: "confirmed-1", patient_name: "Confirmed Patient", status: "confirmed" },
        ]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(html).toContain("CANCELLED");
    expect(html).toContain("line-through");
    expect(html).toContain("bg-[#ebe8e2]");
    expect(html).toContain("Cancelled Patient");
    expect(html).toContain("Former time");
    expect(html).toContain("Moved Patient");
    expect(html).toContain("Confirmed Patient");
    expect(html.match(/Moved Patient/g)?.length).toBeGreaterThanOrEqual(2);
    expect(html).toContain(">rescheduled<");
    expect(html).not.toContain("bg-emerald-100");
  });

  it("hides cancelled visits when the filter is on", () => {
    const html = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[
          { ...visit, status: "cancelled" },
          { ...visit, id: "kept", patient_name: "Active Patient", status: "confirmed" },
        ]}
        blocks={[]}
        hideCancelled
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(html).not.toContain("Meera Shah");
    expect(html).not.toContain("CANCELLED");
    expect(html).toContain("Active Patient");
  });
});

describe("appointment details", () => {
  it("shows the visit and the actions that change it", () => {
    const html = text(
      <MemoryRouter>
        <AppointmentPanel
          appointment={visit}
          error="That time overlaps another appointment."
          pending={null}
          onClose={() => {}}
          onConfirm={() => {}}
          onReschedule={() => {}}
          onComplete={() => {}}
          onCancel={() => {}}
        />
      </MemoryRouter>,
    );
    expect(html).toContain("Meera Shah");
    expect(html).toContain("ENT consultation");
    expect(html).toContain("Bring reports");
    expect(html).toContain("Confirm appointment");
    expect(html).toContain("Reschedule");
    expect(html).toContain("Mark completed");
    expect(html).toContain("Cancel visit");
    expect(html).toContain("That time overlaps another appointment.");
    expect(html).toContain("No appointment update has been recorded.");
  });

  it("shows a dry-run lifecycle notice on the visit panel", () => {
    const html = text(
      <MemoryRouter>
        <AppointmentPanel
          appointment={{
            ...visit,
            notifications: [
              {
                id: "notice-1",
                event: "booked",
                status: "Sent",
                sent_at: "2026-10-28T00:00:00.000Z",
                error_message: null,
                whatsapp_message_id: "dry-run:notice-1",
              },
            ],
          }}
          error=""
          pending={null}
          onClose={() => {}}
          onConfirm={() => {}}
          onReschedule={() => {}}
          onComplete={() => {}}
          onCancel={() => {}}
        />
      </MemoryRouter>,
    );
    expect(html).toContain("WhatsApp confirmation");
    expect(html).toContain("Sent (dry run)");
    expect(html).toContain("WhatsApp updates");
    expect(html).toContain("Appointment booked: Sent (dry run)");
    expect(html).toContain("Confirm appointment");
  });

  it("hides confirm for cancelled, completed, and no-show visits", () => {
    for (const status of ["cancelled", "completed", "no_show", "confirmed"]) {
      const html = text(
        <MemoryRouter>
          <AppointmentPanel
            appointment={{ ...visit, status }}
            error=""
            pending={null}
            onClose={() => {}}
            onConfirm={() => {}}
            onReschedule={() => {}}
            onComplete={() => {}}
            onCancel={() => {}}
          />
        </MemoryRouter>,
      );
      expect(html).not.toContain("Confirm appointment");
    }
  });
});

describe("request to appointment", () => {
  const request: ConsultationRequest = {
    id: "request-1",
    patient_id: "patient-1",
    name: "Meera Shah",
    phone_number: "+919876543211",
    email: null,
    service: "ent_consultation",
    concern: "Sinus pressure",
    preferred_timing: "",
    source: "staff",
    status: "new",
    conversation_id: null,
    appointment_id: null,
    notes: "",
    created_at: "2026-10-28T00:00:00.000Z",
    updated_at: "2026-10-28T00:00:00.000Z",
  };

  it("offers booking only while the request has a patient and no visit", () => {
    const ready = text(
      <MemoryRouter>
        <RequestDetailView request={request} notes="" pending={null} onNotes={() => {}} onSaveNotes={() => {}} onStatus={() => {}} />
      </MemoryRouter>,
    );
    expect(ready).toContain('href="/appointments?request=request-1"');
    expect(ready).toContain("Book appointment");

    const unlinked = text(
      <MemoryRouter>
        <RequestDetailView
          request={{ ...request, patient_id: null }}
          notes=""
          pending={null}
          onNotes={() => {}}
          onSaveNotes={() => {}}
          onStatus={() => {}}
        />
      </MemoryRouter>,
    );
    expect(unlinked).toContain("Link a patient before booking a visit");
    expect(unlinked).not.toContain("Book appointment");
  });
});

describe("appointment form validation", () => {
  it("explains that visit times are India time before a visit is saved", () => {
    const html = text(
      <AppointmentForm mode="create" onClose={() => {}} onSaved={() => {}} />,
    );
    expect(html).toContain("Times are India time");
    expect(html).not.toContain("rest");
    expect(html).toContain("Create appointment");
    expect(html).toContain("New Clinic");
    expect(html).toContain("Old Clinic");
  });

  it("lists every appointment type and only 15-minute choices", () => {
    const html = text(<AppointmentForm mode="create" onClose={() => {}} onSaved={() => {}} />);
    for (const label of [
      "ENT consultation",
      "Rhinoplasty consultation",
      "Follow-up",
      "Audiogram",
      "Post-op visit",
      "Allergy test",
      "Hearing aid trial",
      "Rhinoplasty simulation",
      "Surgery",
      "Other",
    ]) {
      expect(html).toContain(label);
    }
    expect(html).toContain("12:00 PM");
    expect(html).toContain("12:15 PM");
    expect(html).toContain("12:30 PM");
    expect(html).toContain("12:45 PM");
    expect(html).toContain("1:00 PM");
    expect(html).toContain("11:00 AM");
    expect(html).toContain("6:30 PM");
    expect(html).toContain("2:30 PM");
    expect(html).not.toContain(">12:00 AM<");
    expect(html).not.toContain(">1:00 AM<");
    expect(html).not.toContain(">2:00 AM<");
    expect(html).not.toContain("3:15 PM");
    expect(html).not.toContain("4:00 PM");
    expect(html).not.toContain("1:03 PM");
    expect(html).not.toContain("1:37 PM");
    expect(html).not.toContain('type="time"');
  });

  it("offers 8:00 AM only for a 2-hour visit and keeps a stored break-time start", () => {
    const twoHour = text(
      <AppointmentForm
        mode="create"
        durationMinutes={120}
        typeSettings={[{ appointment_type: "surgery", duration_minutes: 120, buffer_before_minutes: 0, buffer_after_minutes: 0 }]}
        initialType="surgery"
        onClose={() => {}}
        onSaved={() => {}}
      />,
    );
    expect(twoHour).toContain("8:00 AM");
    expect(twoHour).toContain("No appointments from 3:00 PM–6:30 PM");

    const fifteen = text(
      <AppointmentForm
        mode="create"
        durationMinutes={15}
        typeSettings={[{ appointment_type: "follow_up", duration_minutes: 15, buffer_before_minutes: 0, buffer_after_minutes: 0 }]}
        initialType="follow_up"
        onClose={() => {}}
        onSaved={() => {}}
      />,
    );
    expect(fifteen).toContain("8:45 PM");
    expect(fifteen).toContain("9:00 PM");

    const kept = text(
      <AppointmentForm
        mode="edit"
        initial={{
          ...visit,
          start_time: "2026-10-28T10:00:00.000Z",
          end_time: "2026-10-28T10:30:00.000Z",
        }}
        onClose={() => {}}
        onSaved={() => {}}
      />,
    );
    expect(kept).toContain("3:30 PM");
    expect(kept).toContain("Save changes");
  });

  it("asks for a custom name when the visit is Other and keeps an irregular saved time", () => {
    const html = text(
      <AppointmentForm
        mode="edit"
        initial={{
          ...visit,
          appointment_type: "other",
          custom_type_name: "CT Scan Review",
          start_time: "2026-10-28T04:33:00.000Z",
          end_time: "2026-10-28T05:10:00.000Z",
        }}
        onClose={() => {}}
        onSaved={() => {}}
      />,
    );
    expect(html).toContain("Appointment name");
    expect(html).toContain("CT Scan Review");
    expect(html).toContain("10:03 AM");
    expect(html).toContain("Save changes");
  });
});

describe("calendar time axis and colours", () => {
  it("shows hourly labels, the colour legend, and a custom visit name", () => {
    const html = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[{ ...visit, appointment_type: "other", custom_type_name: "CT Scan Review" }]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(html).toContain("9 AM");
    expect(html).toContain("10 AM");
    expect(html).toContain("12 PM");
    expect(html).toContain("Appointment colours");
    expect(html).toContain("Allergy test");
    expect(html).toContain("Audiogram");
    expect(html).toContain("Hearing aid trial");
    expect(html).toContain("CT Scan Review");
    expect(html).toContain("top:72px");
    expect(html).toContain("bg-[#e6d5b8]");
    expect(html).toContain("Old Clinic");
    expect(html).toContain("New Clinic");
  });

  it("keeps a cancelled surgery grey and a completed visit dashed", () => {
    const html = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[
          { ...visit, id: "surgery-cancelled", appointment_type: "surgery", status: "cancelled", patient_name: "Cancelled Surgery" },
          {
            ...visit,
            id: "follow-done",
            appointment_type: "follow_up",
            status: "completed",
            patient_name: "Completed Follow-up",
            start_time: "2026-10-28T05:00:00.000Z",
            end_time: "2026-10-28T05:30:00.000Z",
          },
        ]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    const cancelled = html.match(/<button[^>]*data-tone="cancelled"[^>]*>/)?.[0] ?? "";
    expect(cancelled).toContain("bg-[#ebe8e2]");
    expect(cancelled).not.toContain("bg-[#c5dff3]");
    expect(html).toContain("border-dashed");
    expect(html).toContain("Completed Follow-up");
  });

  it("shows surgery notes on the card, truncates long notes, and omits an empty notes area", () => {
    const longNotes = "Prepare theatre, confirm implants, review CT, call anaesthetist, and pack overnight kit.";
    const withNotes = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[
          {
            ...visit,
            appointment_type: "surgery",
            notes: longNotes,
            start_time: "2026-10-28T02:30:00.000Z",
            end_time: "2026-10-28T04:30:00.000Z",
          },
        ]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(withNotes).toContain(longNotes);
    expect(withNotes).toContain("line-clamp-2");

    const emptyNotes = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[{ ...visit, appointment_type: "surgery", notes: "" }]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(emptyNotes).not.toContain("text-[10px] leading-snug text-ink/60");
  });

  it("keeps Old Clinic and New Clinic columns and a horizontally scrollable Monday–Sunday week", () => {
    const day = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[{ ...visit, clinic_location: "old_clinic" }]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(day).toContain("Old Clinic");
    expect(day).toContain("New Clinic");
    expect(day).toContain('data-clinic-lane="old_clinic"');
    expect(day).toContain("overflow-x-auto");
    expect(day).toContain("overflow-hidden");
    expect(day).toContain("Old Clinic");
    expect(day).toContain("New Clinic");

    const week = text(
      <AppointmentCalendar
        mode="week"
        anchor="2026-10-28"
        appointments={[
          { ...visit, clinic_location: "new_clinic" },
          {
            ...visit,
            id: "weekend",
            patient_name: "Weekend Patient",
            start_time: "2026-10-31T05:00:00.000Z",
            end_time: "2026-10-31T05:30:00.000Z",
            clinic_location: "old_clinic",
          },
        ]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(week).toContain("overflow-x-auto");
    expect(week).toContain("overflow-y-auto");
    expect(week).toContain("3.25rem");
    expect(week).toContain(">SAT<");
    expect(week).toContain(">SUN<");
    expect(week).toContain("Weekend Patient");
    expect(week).toContain('data-clinic-lane="old_clinic"');
    expect(week).toContain('data-clinic-lane="new_clinic"');
    expect(week).toContain("Today");
    expect(week).toContain("Previous week");
  });

  it("gives audiogram and hearing aid trial different colours", () => {
    const html = text(
      <AppointmentCalendar
        mode="day"
        anchor="2026-10-28"
        appointments={[
          { ...visit, id: "audio", appointment_type: "audiogram", patient_name: "Audio Patient" },
          {
            ...visit,
            id: "hat",
            appointment_type: "hearing_aid_trial",
            patient_name: "Trial Patient",
            start_time: "2026-10-28T05:00:00.000Z",
            end_time: "2026-10-28T05:30:00.000Z",
          },
        ]}
        blocks={[]}
        onMode={() => {}}
        onAnchor={() => {}}
        onToday={() => {}}
        onSelect={() => {}}
      />,
    );
    expect(html).toContain("bg-[#bfe3e8]");
    expect(html).toContain("bg-[#f0d4a0]");
    expect(html).toContain("Audio Patient");
    expect(html).toContain("Trial Patient");
  });
});
