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
          error="That time overlaps another appointment, including the rest buffer."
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
    expect(html).toContain("That time overlaps another appointment, including the rest buffer.");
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
  it("explains the India-time rest buffer before a visit is saved", () => {
    const html = text(
      <AppointmentForm mode="create" bufferMinutes={60} onClose={() => {}} onSaved={() => {}} />,
    );
    expect(html).toContain("Times are India time");
    expect(html).toContain("60 minutes of rest");
    expect(html).toContain("Create appointment");
  });
});
