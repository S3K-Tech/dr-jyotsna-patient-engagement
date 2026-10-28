import { describe, expect, it } from "vitest";
import {
  applyLinkedPatient,
  consultationSourceLabel,
  consultationStatusLabel,
  createPayload,
  EMPTY_DRAFT,
  statusChangeBody,
  validateDraft,
} from "./consultationRequest";

describe("consultation request form", () => {
  it("requires a name, phone and concern until a patient is linked", () => {
    expect(validateDraft(EMPTY_DRAFT)).toBe("Enter the person's name.");
    expect(validateDraft({ ...EMPTY_DRAFT, name: "Asha Patil" })).toBe("Enter a phone number.");
    expect(validateDraft({ ...EMPTY_DRAFT, name: "Asha Patil", phone_number: "9876543210" })).toBe(
      "Describe the concern or requested service.",
    );
    expect(validateDraft({ ...EMPTY_DRAFT, name: "Asha", phone_number: "9876543210", email: "asha" })).toBe(
      "Enter a valid email address.",
    );
  });

  it("copies the existing patient onto the request", () => {
    const linked = applyLinkedPatient(EMPTY_DRAFT, {
      id: "patient-1",
      name: "Meera Shah",
      phone_number: "+919876543211",
      email: "meera@example.com",
    });
    expect(validateDraft({ ...linked, concern: "Sinus pressure" })).toBe("");
    expect(createPayload({ ...linked, concern: "Sinus pressure", source: "whatsapp" })).toEqual({
      patient_id: "patient-1",
      name: "Meera Shah",
      phone_number: "+919876543211",
      email: "meera@example.com",
      service: null,
      concern: "Sinus pressure",
      preferred_timing: "",
      source: "whatsapp",
      notes: "",
    });
  });

  it("builds a status change without booking a visit", () => {
    expect(statusChangeBody("contacted")).toEqual({ status: "contacted" });
    expect(statusChangeBody("scheduled")).toEqual({ status: "scheduled" });
    expect(statusChangeBody("declined")).toEqual({ status: "declined" });
    expect(statusChangeBody("withdrawn")).toEqual({ status: "withdrawn" });
    expect(() => statusChangeBody("confirmed")).toThrow("Choose a valid request status.");
    expect(consultationStatusLabel("scheduled")).toBe("Scheduled");
    expect(consultationSourceLabel("website")).toBe("Website");
  });
});
