import { MAX_AGE } from "./patientFilters";

/** Staff add-patient form. Consent is absent until the admin chooses yes. */
export type CreatePatientForm = {
  givenName: string;
  surname: string;
  phone: string;
  age: string;
  gender: string;
  address: string;
  city: string;
  email: string;
  optIn: "" | "yes" | "no";
  consentSource: string;
  confirmSharedPhone: boolean;
};

export type CreatePatientErrors = Partial<Record<"givenName" | "surname" | "phone" | "age" | "email" | "address" | "city" | "optIn" | "consentSource", string>>;

export const DUPLICATE_PATIENT_MESSAGE =
  "Patient record already exists. Please open the existing patient profile.";

export function patientDisplayName(form: Pick<CreatePatientForm, "givenName" | "surname">): string {
  return [form.givenName.trim(), form.surname.trim()].filter(Boolean).join(" ");
}

export const EMPTY_CREATE_FORM: CreatePatientForm = {
  givenName: "",
  surname: "",
  phone: "",
  age: "",
  gender: "",
  address: "",
  city: "",
  email: "",
  optIn: "",
  consentSource: "",
  confirmSharedPhone: false,
};

export function validateCreatePatient(form: CreatePatientForm): CreatePatientErrors {
  const errors: CreatePatientErrors = {};
  const given = form.givenName.trim();
  if (!given) errors.givenName = "Given name is required.";
  else if (!/[A-Za-z\u00C0-\u024F]/.test(given)) errors.givenName = "Enter the patient's given name using letters.";
  else if (given.length > 120) errors.givenName = "Given name must be 120 characters or fewer.";
  if (form.surname.trim().length > 120) errors.surname = "Surname must be 120 characters or fewer.";
  const display = [given, form.surname.trim()].filter(Boolean).join(" ");
  if (display.length > 255) errors.surname = "Given name and surname together must be 255 characters or fewer.";

  const phone = form.phone.trim();
  if (!phone) errors.phone = "Phone number is required.";
  else if (!/^\+?[\d\s\-()]{8,32}$/.test(phone)) errors.phone = "Enter a phone number using digits, with an optional leading +.";

  const age = form.age.trim();
  if (age && (!/^\d{1,3}$/.test(age) || Number(age) > MAX_AGE)) {
    errors.age = `Age must be a whole number from 0 to ${MAX_AGE}.`;
  }
  const email = form.email.trim();
  if (email && !/^[^\s@]+@[^\s@]+$/.test(email)) errors.email = "Enter a valid email address.";
  if (form.address.trim().length > 1000) errors.address = "Address must be 1,000 characters or fewer.";
  if (form.city.trim().length > 120) errors.city = "City must be 120 characters or fewer.";

  if (form.optIn !== "yes" && form.optIn !== "no") {
    errors.optIn = "Choose whether this patient has agreed to WhatsApp messages.";
  } else if (form.optIn === "yes" && !form.consentSource.trim()) {
    errors.consentSource = "Select where WhatsApp consent was collected.";
  }
  return errors;
}

/** Payload for POST /api/patients. Omits a date of birth and does not send consent unless the admin chose yes. */
export function createPatientPayload(form: CreatePatientForm): Record<string, unknown> {
  const age = form.age.trim();
  const optedIn = form.optIn === "yes";
  return {
    given_name: form.givenName.trim(),
    surname: form.surname.trim() || null,
    phone_number: form.phone.trim(),
    age: age ? Number(age) : null,
    gender: form.gender || null,
    address: form.address.trim() || null,
    city: form.city.trim() || null,
    email: form.email.trim() || null,
    opt_in: optedIn,
    consent_source: optedIn ? form.consentSource.trim() : null,
    confirm_shared_phone: form.confirmSharedPhone,
  };
}
