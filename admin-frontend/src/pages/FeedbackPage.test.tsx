import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { FeedbackItem, FeedbackSummary } from "../lib/feedback";
import { AppointmentsPage } from "./AppointmentsPage";
import { FeedbackFiltersBar, FeedbackSummaryPanel, FeedbackTable } from "./FeedbackPage";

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

const summary: FeedbackSummary = {
  total_responses: 2,
  average_rating: 4.5,
  distribution: { "1": 0, "2": 0, "3": 0, "4": 1, "5": 1 },
  unanswered: 1,
};

const submitted: FeedbackItem = {
  id: "feedback-1",
  appointment_id: "appointment-1",
  patient_id: "patient-1",
  patient_name: "Meera Kulkarni",
  patient_phone: "+919100000201",
  appointment_type: "ent_consultation",
  appointment_start: "2026-11-20T10:00:00Z",
  rating: 5,
  comments: "The visit was calm and clear.",
  request_status: "submitted",
  delivery_status: "Sent",
  sent_at: "2026-11-20T12:00:00Z",
  submitted_at: "2026-11-20T13:00:00Z",
  scheduled_for: "2026-11-20T12:00:00Z",
  error_message: null,
  created_at: "2026-11-20T10:30:00Z",
};

const waiting: FeedbackItem = {
  ...submitted,
  id: "feedback-2",
  rating: null,
  comments: null,
  request_status: "sent",
  delivery_status: "Failed",
  submitted_at: null,
  error_message: "The feedback template is not configured or not approved.",
};

describe("Feedback page", () => {
  it("offers rating, date, and unanswered filters", () => {
    const html = text(
      <FeedbackFiltersBar
        filters={{ rating: null, dateFrom: "", dateTo: "", unanswered: false }}
        onChange={() => {}}
      />,
    );
    expect(html).toContain("All ratings");
    expect(html).toContain("From");
    expect(html).toContain("To");
    expect(html).toContain("Unanswered only");
  });

  it("shows the response total, average, and distribution", () => {
    const html = text(<FeedbackSummaryPanel summary={summary} />);
    expect(html).toContain("Total responses");
    expect(html).toContain(">2<");
    expect(html).toContain("Average rating");
    expect(html).toContain("4.5");
    expect(html).toContain("Unanswered requests");
    expect(html).toContain("5 stars");
    expect(html).toContain("Rating distribution");
  });

  it("shows the patient, visit, comment, and delivery state", () => {
    const html = text(
      <MemoryRouter>
        <FeedbackTable items={[submitted, waiting]} loading={false} />
      </MemoryRouter>,
    );
    expect(html).toContain('href="/patients/patient-1"');
    expect(html).toContain('href="/appointments/appointment-1"');
    expect(html).toContain("Meera Kulkarni");
    expect(html).toContain("The visit was calm and clear.");
    expect(html).toContain("Submitted");
    expect(html).toContain("Sent");
    expect(html).toContain("Failed");
    expect(html).toContain("The feedback template is not configured or not approved.");
  });
});

describe("Appointments navigation", () => {
  it("links to feedback", () => {
    const html = text(
      <MemoryRouter>
        <AppointmentsPage />
      </MemoryRouter>,
    );
    expect(html).toContain('href="/appointments/feedback"');
    expect(html).toContain("Feedback");
  });
});
