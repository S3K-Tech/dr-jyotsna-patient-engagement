import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Eyebrow, Mark } from "../components/Site";

type FormData = {
  name: string;
  phone: string;
  email: string;
  contactMethod: string;
  concern: string;
  concernType: string;
  message: string;
  timing: string;
  finalContactMethod: string;
};

const initialData: FormData = {
  name: "",
  phone: "",
  email: "",
  contactMethod: "",
  concern: "",
  concernType: "",
  message: "",
  timing: "",
  finalContactMethod: "",
};

export function ConsultationFormPage() {
  const [step, setStep] = useState(1);
  const [data, setData] = useState<FormData>(initialData);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<"editing" | "loading" | "success">("editing");
  const stepHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    stepHeading.current?.focus();
  }, [step]);

  const update = (field: keyof FormData, value: string) => {
    setData((current) => ({ ...current, [field]: value }));
    setErrors((current) => {
      const next = { ...current };
      delete next[field];
      return next;
    });
  };

  const validateStep = () => {
    const nextErrors: Record<string, string> = {};
    if (step === 1) {
      if (!data.name.trim()) nextErrors.name = "Enter your name.";
      if (!data.phone.trim()) nextErrors.phone = "Enter a phone number.";
      if (!data.email.trim()) {
        nextErrors.email = "Enter your email address.";
      } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email)) {
        nextErrors.email = "Enter an email address in the correct format.";
      }
      if (!data.contactMethod) nextErrors.contactMethod = "Choose a preferred contact method.";
    }
    if (step === 2) {
      if (!data.concern) nextErrors.concern = "Choose your primary concern.";
      if (!data.concernType) nextErrors.concernType = "Choose the type of concern.";
    }
    if (step === 3) {
      if (!data.timing) nextErrors.timing = "Choose a preferred consultation timing.";
      if (!data.finalContactMethod) {
        nextErrors.finalContactMethod = "Confirm how you would prefer to be contacted.";
      }
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  };

  const nextStep = () => {
    if (validateStep()) setStep((current) => Math.min(3, current + 1));
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!validateStep()) return;
    setStatus("loading");
    window.setTimeout(() => setStatus("success"), 900);
  };

  if (status === "success") {
    return (
      <main className="form-page form-page--confirmation">
        <section className="form-confirmation" aria-live="polite">
          <Mark />
          <Eyebrow>Enquiry received</Eyebrow>
          <h1>Thank you. The clinic team will review your enquiry.</h1>
          <p>
            A team member will contact you using your preferred method. Submitting an enquiry does
            not confirm an appointment, surgery or treatment.
          </p>
          <div>
            <Link className="button button--primary" to="/">
              <span>Return to Homepage</span>
              <span aria-hidden="true">↗</span>
            </Link>
            <Link className="button button--secondary" to="/rhinoplasty">
              <span>Explore Rhinoplasty</span>
              <span aria-hidden="true">↗</span>
            </Link>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="form-page">
      <section className="form-page__intro">
        <div>
          <Eyebrow>Private rhinoplasty enquiry</Eyebrow>
          <h1>Start with a considered first conversation.</h1>
          <p>
            Share only the information needed for the clinic team to understand your enquiry and
            coordinate the appropriate next step.
          </p>
        </div>
        <div className="form-page__assurance">
          <span>Medical confidentiality</span>
          <p>
            Your information is used only to review and coordinate this enquiry. No patient images
            or detailed medical history are requested here.
          </p>
        </div>
      </section>

      <section className="consultation-flow">
        <nav className="form-progress" aria-label="Consultation enquiry progress">
          {[
            ["01", "About You"],
            ["02", "Your Concern"],
            ["03", "Preferred Connection"],
          ].map(([number, label], index) => {
            const itemStep = index + 1;
            return (
              <div
                key={number}
                className={step === itemStep ? "active" : step > itemStep ? "complete" : ""}
                aria-current={step === itemStep ? "step" : undefined}
              >
                <span>{number}</span>
                <strong>{label}</strong>
              </div>
            );
          })}
        </nav>

        <form onSubmit={submit} noValidate>
          <div className="consultation-flow__heading">
            <span>Step {step} of 3</span>
            <h2 ref={stepHeading} tabIndex={-1}>
              {step === 1 && "About You"}
              {step === 2 && "Your Concern"}
              {step === 3 && "Preferred Connection"}
            </h2>
            <p>
              {step === 1 && "How can the clinic team reach you?"}
              {step === 2 && "Share the primary reason for your enquiry."}
              {step === 3 && "Tell us how and when you would prefer to connect."}
            </p>
          </div>

          {step === 1 && (
            <div className="form-fields">
              <Field label="Full name" error={errors.name}>
                <input
                  type="text"
                  value={data.name}
                  onChange={(event) => update("name", event.target.value)}
                  autoComplete="name"
                  aria-invalid={Boolean(errors.name)}
                />
              </Field>
              <Field label="Phone number" error={errors.phone}>
                <input
                  type="tel"
                  value={data.phone}
                  onChange={(event) => update("phone", event.target.value)}
                  autoComplete="tel"
                  aria-invalid={Boolean(errors.phone)}
                />
              </Field>
              <Field label="Email address" error={errors.email}>
                <input
                  type="email"
                  value={data.email}
                  onChange={(event) => update("email", event.target.value)}
                  autoComplete="email"
                  aria-invalid={Boolean(errors.email)}
                />
              </Field>
              <ChoiceGroup
                legend="Preferred contact method"
                name="contactMethod"
                value={data.contactMethod}
                options={["WhatsApp", "Phone call", "Email"]}
                error={errors.contactMethod}
                onChange={(value) => update("contactMethod", value)}
              />
            </div>
          )}

          {step === 2 && (
            <div className="form-fields">
              <Field label="Primary concern" error={errors.concern}>
                <select
                  value={data.concern}
                  onChange={(event) => update("concern", event.target.value)}
                  aria-invalid={Boolean(errors.concern)}
                >
                  <option value="">Select a concern</option>
                  <option>Primary rhinoplasty</option>
                  <option>Revision rhinoplasty</option>
                  <option>Post-traumatic concern</option>
                  <option>Breathing and nasal structure</option>
                  <option>Not sure yet</option>
                </select>
              </Field>
              <ChoiceGroup
                legend="Type of concern"
                name="concernType"
                value={data.concernType}
                options={["Functional", "Aesthetic", "Both"]}
                error={errors.concernType}
                onChange={(value) => update("concernType", value)}
              />
              <Field label="Optional short message">
                <textarea
                  value={data.message}
                  onChange={(event) => update("message", event.target.value)}
                  maxLength={500}
                  rows={5}
                  placeholder="Briefly describe what you would like assessed."
                />
              </Field>
            </div>
          )}

          {step === 3 && (
            <div className="form-fields">
              <Field label="Preferred consultation timing" error={errors.timing}>
                <select
                  value={data.timing}
                  onChange={(event) => update("timing", event.target.value)}
                  aria-invalid={Boolean(errors.timing)}
                >
                  <option value="">Select a preference</option>
                  <option>Earliest available</option>
                  <option>Within the next month</option>
                  <option>Planning for a later date</option>
                  <option>Need guidance from the clinic team</option>
                </select>
              </Field>
              <ChoiceGroup
                legend="Confirm preferred contact method"
                name="finalContactMethod"
                value={data.finalContactMethod}
                options={["WhatsApp", "Phone call", "Email"]}
                error={errors.finalContactMethod}
                onChange={(value) => update("finalContactMethod", value)}
              />
              <div className="form-review">
                <span>Enquiry summary</span>
                <dl>
                  <div>
                    <dt>Name</dt>
                    <dd>{data.name}</dd>
                  </div>
                  <div>
                    <dt>Concern</dt>
                    <dd>{data.concern} · {data.concernType}</dd>
                  </div>
                  <div>
                    <dt>Contact</dt>
                    <dd>{data.finalContactMethod || data.contactMethod}</dd>
                  </div>
                </dl>
              </div>
            </div>
          )}

          <div className="form-controls">
            {step > 1 ? (
              <button type="button" className="button button--secondary" onClick={() => setStep(step - 1)}>
                <span aria-hidden="true">←</span>
                <span>Back</span>
              </button>
            ) : (
              <Link className="form-controls__cancel" to="/rhinoplasty">Cancel</Link>
            )}
            {step < 3 ? (
              <button type="button" className="button button--primary" onClick={nextStep}>
                <span>Continue</span>
                <span aria-hidden="true">→</span>
              </button>
            ) : (
              <button type="submit" className="button button--primary" disabled={status === "loading"}>
                <span>{status === "loading" ? "Sending enquiry…" : "Submit Enquiry"}</span>
                <span aria-hidden="true">{status === "loading" ? "·" : "↗"}</span>
              </button>
            )}
          </div>
          <p className="form-disclaimer">
            Submitting this form does not guarantee an appointment, procedure or treatment.
          </p>
        </form>
      </section>
    </main>
  );
}

function Field({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={`form-field${error ? " form-field--error" : ""}`}>
      <span>{label}</span>
      {children}
      {error && <small role="alert">{error}</small>}
    </label>
  );
}

function ChoiceGroup({
  legend,
  name,
  value,
  options,
  error,
  onChange,
}: {
  legend: string;
  name: string;
  value: string;
  options: string[];
  error?: string;
  onChange: (value: string) => void;
}) {
  return (
    <fieldset className={`choice-group${error ? " choice-group--error" : ""}`}>
      <legend>{legend}</legend>
      <div>
        {options.map((option) => (
          <label key={option}>
            <input
              type="radio"
              name={name}
              value={option}
              checked={value === option}
              onChange={() => onChange(option)}
            />
            <span>{option}</span>
          </label>
        ))}
      </div>
      {error && <small role="alert">{error}</small>}
    </fieldset>
  );
}
