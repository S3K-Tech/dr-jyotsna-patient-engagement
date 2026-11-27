import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { ConsultationRequest } from "../lib/consultationRequest";
import { AppointmentsPage } from "./AppointmentsPage";
import { ConsultationRequestsPage, RequestForm } from "./ConsultationRequestsPage";
import { RequestDetailView } from "./ConsultationRequestDetailPage";

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    admin: { id: "a1", email: "admin@clinic.test", full_name: "Admin", role: "admin" },
    token: "token",
    login: async () => {},
    logout: () => {},
  }),
}));

vi.mock("../services/api", () => ({
  api: vi.fn(() => new Promise(() => {})),
  friendlyError: (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback),
}));

function text(node: ReactElement) {
  return renderToStaticMarkup(node);
}

const request: ConsultationRequest = {
  id: "request-1",
  patient_id: "patient-1",
  name: "Meera Shah",
  phone_number: "+919876543211",
  email: "meera@example.com",
  service: "ent_consultation",
  concern: "Sinus pressure",
  preferred_timing: "Saturday afternoon",
  source: "whatsapp",
  status: "new",
  conversation_id: null,
  appointment_id: "appointment-1",
  notes: "Waiting for a call back",
  created_at: "2026-10-28T05:00:00Z",
  updated_at: "2026-10-28T05:00:00Z",
};

describe("Consultation requests page", () => {
  it("lists statuses and explains that a request is not a booking", () => {
    const html = text(
      <MemoryRouter>
        <ConsultationRequestsPage />
      </MemoryRouter>,
    );
    expect(html).toContain("Consultation requests");
    expect(html).toContain("Recording a request does not book a visit.");
    expect(html).toContain("+ New request");
    expect(html).toContain("Search by name or phone");
    expect(html).toContain("Created on");
    expect(html).toContain("Declined or withdrawn");
    for (const label of ["All", "New", "Contacted", "Scheduled", "Declined", "Withdrawn"]) {
      expect(html).toContain(label);
    }
    expect(html).not.toContain("New consultation request");
  });

  it("can link an existing patient while recording a request", () => {
    const html = text(<RequestForm onClose={() => {}} onCreated={() => {}} />);
    expect(html).toContain("Link an existing patient (optional)");
    expect(html).toContain("Search patients by name or phone");
    expect(html).toContain("Requested service");
    expect(html).toContain("Preferred timing");
    expect(html).toContain("Save request");
  });
});

describe("Appointments navigation", () => {
  it("links to consultation requests", () => {
    const html = text(
      <MemoryRouter>
        <AppointmentsPage />
      </MemoryRouter>,
    );
    expect(html).toContain('href="/appointments/requests"');
    expect(html).toContain("Consultation requests");
  });
});

describe("Consultation request detail", () => {
  it("shows the linked patient and appointment and every status", () => {
    const html = text(
      <MemoryRouter>
        <RequestDetailView
          request={request}
          notes={request.notes}
          pending={null}
          onNotes={() => {}}
          onSaveNotes={() => {}}
          onStatus={() => {}}
        />
      </MemoryRouter>,
    );
    expect(html).toContain("Meera Shah");
    expect(html).toContain('href="/patients/patient-1"');
    expect(html).toContain("View patient");
    expect(html).toContain('href="/appointments/appointment-1"');
    expect(html).toContain("View appointment");
    expect(html).toContain("Sinus pressure");
    expect(html).toContain('id="request-detail-concern"');
    expect(html).toContain('id="request-detail-timing"');
    expect(html).toContain("Saturday afternoon");
    expect(html).toContain("Staff notes");
    expect(html).toContain("ENT consultation");
    expect(html).toContain("WhatsApp");
    expect(html).toContain("View appointment");
    for (const label of ["New", "Contacted", "Scheduled", "Declined", "Withdrawn"]) {
      expect(html).toContain(label);
    }
    expect(html).toContain('aria-pressed="true"');
  });
});
