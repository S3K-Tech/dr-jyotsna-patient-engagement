import { describe, expect, it } from "vitest";
import {
  applyLinkedPatient,
  canBookRequest,
  canChangeStatus,
  consultationListParams,
  consultationSourceLabel,
  consultationStatusLabel,
  createPayload,
  detailDraftFromRequest,
  detailSaveBody,
  EMPTY_DRAFT,
  statusChangeBody,
  validateDetailDraft,
  validateDraft,
  type ConsultationRequest,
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

  it("saves concern, timing, and notes through the request payload", () => {
    const request = {
      id: "request-1",
      patient_id: null,
      name: "Asha Patil",
      phone_number: "+919876543210",
      email: null,
      service: null,
      concern: "Blocked nose",
      preferred_timing: "Weekday mornings",
      source: "staff",
      status: "new",
      conversation_id: null,
      appointment_id: null,
      notes: "",
      created_at: "2026-11-26T05:00:00Z",
      updated_at: "2026-11-26T05:00:00Z",
    } satisfies ConsultationRequest;
    const draft = detailDraftFromRequest(request);
    expect(validateDetailDraft({ ...draft, concern: "   " })).toBe("Describe the concern or requested service.");
    expect(detailSaveBody({ ...draft, concern: "Sinus pressure", preferred_timing: "Saturday afternoon" })).toEqual({
      name: "Asha Patil",
      phone_number: "+919876543210",
      concern: "Sinus pressure",
      preferred_timing: "Saturday afternoon",
      source: "staff",
    });
  });

  it("allows only forward status moves and one booking", () => {
    expect(canChangeStatus("new", "contacted")).toBe(true);
    expect(canChangeStatus("contacted", "scheduled")).toBe(true);
    expect(canChangeStatus("scheduled", "declined")).toBe(true);
    expect(canChangeStatus("declined", "withdrawn")).toBe(true);
    expect(canChangeStatus("withdrawn", "new")).toBe(false);
    expect(canChangeStatus("scheduled", "new")).toBe(false);
    expect(canBookRequest({ patient_id: "patient-1", appointment_id: null, status: "contacted" })).toBe(true);
    expect(canBookRequest({ patient_id: null, appointment_id: null, status: "new" })).toBe(false);
    expect(canBookRequest({ patient_id: "patient-1", appointment_id: "visit-1", status: "new" })).toBe(false);
    expect(canBookRequest({ patient_id: "patient-1", appointment_id: null, status: "declined" })).toBe(false);
  });

  it("asks the server to filter instead of loading every request", () => {
    const params = consultationListParams({
      filter: "closed",
      search: " 98765 ",
      createdOn: "2026-11-26",
      limit: 50,
      offset: 0,
    });
    expect(params.get("view")).toBe("closed");
    expect(params.get("status")).toBeNull();
    expect(params.get("search")).toBe("98765");
    expect(params.get("created_on")).toBe("2026-11-26");
    expect(params.get("limit")).toBe("50");
    expect(params.get("offset")).toBe("0");

    const uncontacted = consultationListParams({
      filter: "new",
      search: "",
      createdOn: "",
      limit: 50,
      offset: 0,
    });
    expect(uncontacted.get("status")).toBe("new");
    expect(uncontacted.has("search")).toBe(false);
    expect(uncontacted.has("created_on")).toBe(false);
  });
});
