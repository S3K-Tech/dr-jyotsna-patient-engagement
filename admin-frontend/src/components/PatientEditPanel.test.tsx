import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Patient } from "../types";
import { PatientEditPanel } from "./PatientEditPanel";

const patient: Patient = {
  id: "p1",
  name: "Asha Synthetic",
  phone_number: "+919000000001",
  email: null,
  status: "active",
  created_at: "2026-10-23T10:00:00Z",
  updated_at: "2026-10-23T10:00:00Z",
  last_interaction_at: null,
  whatsapp_opt_in: true,
  is_primary_contact: true,
  date_of_birth: null,
  gender: "female",
  age: 34,
  age_recorded_on: "2026-10-01",
  address: null,
  city: "Pune",
  source: "manual",
  review_reason: null,
  segments: ["rhinoplasty_interested", "general_ent", "clinic_updates"],
  consent: {
    channel: "whatsapp",
    opted_in: true,
    consent_source: "Front desk",
    consent_timestamp: "2026-10-23T10:00:00Z",
    opted_out_at: null,
  },
};

describe("PatientEditPanel", () => {
  it("edits the profile without communication preferences", () => {
    const html = renderToStaticMarkup(
      <PatientEditPanel patient={patient} onClose={() => {}} onSaved={() => {}} />,
    );
    expect(html).toContain("Edit patient");
    expect(html).toContain("Patient status");
    expect(html).toContain("WhatsApp consent and opt-outs are not edited here.");
    expect(html).not.toContain("Preferences");
    expect(html).not.toContain("Rhinoplasty");
    expect(html).not.toContain("General ENT");
    expect(html).not.toContain("Clinic updates");
  });
});
