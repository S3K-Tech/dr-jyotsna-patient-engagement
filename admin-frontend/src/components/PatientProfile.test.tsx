import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Patient } from "../types";
import { PatientProfile, consentSummary } from "./PatientProfile";

const base: Patient = {
  id: "p1",
  name: "Asha Synthetic",
  phone_number: "+919000000001",
  email: null,
  status: "active",
  created_at: "2026-10-23T10:00:00Z",
  updated_at: "2026-10-23T10:00:00Z",
  last_interaction_at: null,
  whatsapp_opt_in: false,
  is_primary_contact: true,
  date_of_birth: null,
  gender: null,
  age: null,
  age_recorded_on: null,
  address: null,
  city: null,
  source: "import",
  review_reason: null,
  segments: [],
  consent: null,
};

function text(patient: Patient) {
  const cells = renderToStaticMarkup(<PatientProfile patient={patient} />)
    .split(/<[^>]+>/)
    .filter(Boolean);
  return `|${cells.join("||")}|`;
}

describe("PatientProfile", () => {
  it("marks every missing demographic value instead of inventing one", () => {
    const html = text(base);
    for (const label of ["Email", "Age", "Date of birth", "Gender", "Address", "City"]) {
      expect(html).toContain(`|${label}||Not recorded|`);
    }
    expect(html).toContain("No active opt-in");
    expect(html).toContain("No interactions yet");
  });

  it("shows recorded demographics", () => {
    const html = text({
      ...base,
      age: 34,
      age_recorded_on: "2026-10-23",
      gender: "female",
      address: "12 Example Lane",
      city: "Pune",
    });
    expect(html).toContain("34 years (as of 23 Oct 2026)");
    expect(html).toContain("Female");
    expect(html).toContain("12 Example Lane");
    expect(html).toContain("Pune");
    expect(html).toContain("|Date of birth||Not recorded|");
    expect(html).toContain("Imported from a patient file");
  });

  it("does not show communication preferences", () => {
    const html = text({
      ...base,
      segments: ["rhinoplasty_interested", "general_ent", "clinic_updates"],
    });
    expect(html).not.toContain("Preferences");
    expect(html).not.toContain("Rhinoplasty");
    expect(html).not.toContain("General ENT");
    expect(html).not.toContain("Clinic updates");
    expect(html).not.toContain("rhinoplasty_interested");
  });

  it("summarises consent without treating a phone number as consent", () => {
    expect(consentSummary(base)).toBe("No active opt-in");
    expect(consentSummary({ ...base, whatsapp_opt_in: true })).toBe("Opted in");
    const optedOut = { channel: "whatsapp", opted_in: false, consent_source: null, consent_timestamp: null, opted_out_at: "2026-10-01T00:00:00Z" };
    expect(consentSummary({ ...base, consent: optedOut })).toBe("Opted out");
  });

  it("shows the consent that sending enforces, including an opt-out on a shared phone", () => {
    const optedIn = { channel: "whatsapp", opted_in: true, consent_source: "Front desk", consent_timestamp: "2026-10-23T00:00:00Z", opted_out_at: null };
    const decision = {
      consent_state: "opted_out" as const,
      phone_opted_out: true,
      opted_out_on_other_record: true,
      campaigns_allowed: false,
      campaign_blocks: [{ code: "phone_opted_out", message: "Another patient sharing this phone number opted out." }],
      reminders_allowed: false,
      reminder_blocks: [{ code: "opted_out", message: "This WhatsApp number has opted out." }],
      replies_allowed: false,
      reply_blocks: [{ code: "phone_opted_out", message: "Another patient sharing this phone number opted out." }],
    };
    expect(consentSummary({ ...base, whatsapp_opt_in: true, consent: optedIn, send_eligibility: decision })).toBe(
      "Opted out (another patient on this phone number)",
    );
    const inactiveButOptedIn = {
      ...decision,
      consent_state: "opted_in" as const,
      phone_opted_out: false,
      opted_out_on_other_record: false,
      campaign_blocks: [{ code: "inactive", message: "Patient status is Inactive." }],
      reminder_blocks: [{ code: "inactive", message: "Patient is inactive." }],
    };
    expect(consentSummary({ ...base, status: "inactive", consent: optedIn, send_eligibility: inactiveButOptedIn })).toBe("Opted in");
  });
});
