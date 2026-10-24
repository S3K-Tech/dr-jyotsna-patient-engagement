import { describe, expect, it } from "vitest";
import type { Patient } from "../types";
import { changedFields, formFromPatient, validatePatientForm } from "./patientEdit";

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
  gender: null,
  age: 34,
  age_recorded_on: "2026-10-01",
  address: null,
  city: "Pune",
  source: "manual",
  review_reason: null,
  segments: ["general_ent"],
  consent: { channel: "whatsapp", opted_in: true, consent_source: "Front desk", consent_timestamp: "2026-10-23T10:00:00Z", opted_out_at: null },
};

const now = new Date("2026-10-23T12:00:00Z");

describe("patient edit form", () => {
  it("sends nothing when nothing changed", () => {
    expect(changedFields(patient, formFromPatient(patient))).toEqual({});
  });

  it("sends only changed fields and clears emptied optional fields", () => {
    const form = { ...formFromPatient(patient), name: " Asha Edited ", city: "", age: "35" };
    expect(changedFields(patient, form)).toEqual({ name: "Asha Edited", city: null, age: 35 });
  });

  it("does not send communication preferences", () => {
    expect(formFromPatient(patient)).not.toHaveProperty("segment_slugs");
    const changes = changedFields(patient, { ...formFromPatient(patient), name: "Asha Edited" });
    expect(changes).toEqual({ name: "Asha Edited" });
    expect(changes).not.toHaveProperty("segment_slugs");
  });

  it("never includes consent fields", () => {
    const changes = changedFields(patient, { ...formFromPatient(patient), status: "inactive" });
    for (const key of ["whatsapp_opt_in", "consent", "opt_in", "opted_out_at", "consent_source"]) {
      expect(changes).not.toHaveProperty(key);
    }
  });

  it("keeps age and date of birth independent", () => {
    const changes = changedFields(patient, { ...formFromPatient(patient), age: "" });
    expect(changes).toEqual({ age: null });
    expect(changes).not.toHaveProperty("date_of_birth");
  });

  it("reports validation errors", () => {
    const form = {
      ...formFromPatient(patient),
      name: "  ",
      phone_number: "abc",
      email: "not-an-email",
      age: "131",
      date_of_birth: "2026-10-24",
    };
    expect(Object.keys(validatePatientForm(form, now)).sort()).toEqual(["age", "date_of_birth", "email", "name", "phone_number"]);
    expect(validatePatientForm({ ...formFromPatient(patient), date_of_birth: "1880-01-01" }, now).date_of_birth).toMatch(/130 years/);
    expect(validatePatientForm(formFromPatient(patient), now)).toEqual({});
  });
});
