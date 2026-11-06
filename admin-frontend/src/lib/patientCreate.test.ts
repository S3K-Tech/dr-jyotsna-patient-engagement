import { describe, expect, it } from "vitest";
import {
  createPatientPayload,
  DUPLICATE_PATIENT_MESSAGE,
  EMPTY_CREATE_FORM,
  patientDisplayName,
  validateCreatePatient,
  type CreatePatientForm,
} from "./patientCreate";

function form(overrides: Partial<CreatePatientForm> = {}): CreatePatientForm {
  return { ...EMPTY_CREATE_FORM, givenName: "Asha", phone: "9000000901", optIn: "no", ...overrides };
}

describe("validateCreatePatient", () => {
  it("requires a name, phone, and an explicit consent choice", () => {
    const errors = validateCreatePatient(EMPTY_CREATE_FORM);
    expect(errors.givenName).toMatch(/required/i);
    expect(errors.phone).toMatch(/required/i);
    expect(errors.optIn).toMatch(/agreed/i);
    expect(errors.consentSource).toBeUndefined();
  });

  it("requires a consent source only after an explicit yes", () => {
    expect(validateCreatePatient(form({ optIn: "yes" })).consentSource).toMatch(/collected/i);
    expect(validateCreatePatient(form({ optIn: "yes", consentSource: "In clinic" }))).toEqual({});
    expect(validateCreatePatient(form())).toEqual({});
  });

  it("rejects an age that is not a whole number in range and a phone that is not a number", () => {
    const errors = validateCreatePatient(form({ age: "131", phone: "12", email: "not-an-email", givenName: "123" }));
    expect(errors.age).toMatch(/0 to 130/);
    expect(errors.phone).toMatch(/digits/);
    expect(errors.email).toMatch(/email/i);
    expect(errors.givenName).toMatch(/letters/);
  });
});

describe("createPatientPayload", () => {
  it("sends every supported field and records consent only for an explicit yes", () => {
    const payload = createPatientPayload(
      form({
        surname: "Rao",
        age: "34",
        gender: "female",
        address: " 12 Example Lane ",
        city: "Pune",
        email: "asha@example.test",
        optIn: "yes",
        consentSource: "In clinic",
        confirmSharedPhone: true,
      }),
    );
    expect(payload).toEqual({
      given_name: "Asha",
      surname: "Rao",
      phone_number: "9000000901",
      age: 34,
      gender: "female",
      address: "12 Example Lane",
      city: "Pune",
      email: "asha@example.test",
      opt_in: true,
      consent_source: "In clinic",
      confirm_shared_phone: true,
    });
    expect(payload).not.toHaveProperty("date_of_birth");
    expect(payload).not.toHaveProperty("record_number");
    expect(payload).not.toHaveProperty("segment_slugs");
  });

  it("does not send a consent source when the patient has not agreed", () => {
    const payload = createPatientPayload(form({ consentSource: "In clinic", age: "", surname: "" }));
    expect(payload.opt_in).toBe(false);
    expect(payload.consent_source).toBeNull();
    expect(payload.age).toBeNull();
    expect(payload.surname).toBeNull();
  });
});

describe("patientDisplayName", () => {
  it("joins the given name and surname the same way the record is stored", () => {
    expect(patientDisplayName(form({ givenName: " Asha ", surname: " Rao " }))).toBe("Asha Rao");
    expect(DUPLICATE_PATIENT_MESSAGE).toBe("Patient record already exists. Please open the existing patient profile.");
  });
});
