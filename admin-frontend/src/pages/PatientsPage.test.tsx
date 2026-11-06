import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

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
}));

import { CreatePatient, DuplicatePatientNotice, PatientsPage } from "./PatientsPage";

function text(node: ReactElement) {
  return renderToStaticMarkup(node);
}

describe("Patients listing", () => {
  it("shows only the kept columns", () => {
    const html = text(
      <MemoryRouter>
        <PatientsPage />
      </MemoryRouter>,
    );
    for (const heading of ["Name", "Phone", "Age", "Gender", "WhatsApp opt-in"]) {
      expect(html).toContain(`>${heading}<`);
    }
    expect(html).not.toContain(">Segment<");
    expect(html).not.toContain("Last interaction");
    expect(html).not.toContain(">Status<");
    expect(html).toContain("Import patients");
    expect(html).toContain("Add patient");
    expect(html).toContain("Search name or phone");
    expect(html).toContain("Filters");
  });
});

describe("Add patient", () => {
  it("collects the clinic fields and an explicit consent choice", () => {
    const html = text(<CreatePatient onClose={() => {}} onCreated={() => {}} />);
    for (const label of ["Given name", "Surname (optional)", "Phone number", "Age (optional)", "Gender (optional)", "Full address (optional)", "City (optional)"]) {
      expect(html).toContain(label);
    }
    expect(html).toContain("Yes — the patient has agreed to WhatsApp messages");
    expect(html).toContain("No — consent has not been given");
    expect(html).toContain("Record consent only when the patient has agreed.");
    expect(html).not.toContain("Where was consent collected?");
    expect(html).not.toContain("Date of birth");
    expect(html).not.toContain("Record number");
    expect(html).not.toContain("Interests");
    expect(html).not.toContain("Preferences");
    expect(html).not.toContain("Rhinoplasty");
    expect(html).not.toContain("General ENT");
    expect(html).not.toContain("Clinic updates");
    expect(html).not.toContain('type="checkbox"');
    expect(html).not.toContain("checked");
    expect(html).not.toContain("Patient record already exists");
  });

  it("links to the existing profile when the same person is already saved", () => {
    const html = text(
      <MemoryRouter>
        <DuplicatePatientNotice patientId="patient-22" />
      </MemoryRouter>,
    );
    expect(html).toContain("Patient record already exists. Please open the existing patient profile.");
    expect(html).toContain('href="/patients/patient-22"');
    expect(html).toContain("Open existing patient profile");
  });
});
