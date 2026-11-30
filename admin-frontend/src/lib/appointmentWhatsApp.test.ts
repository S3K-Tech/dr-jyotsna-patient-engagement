import { describe, expect, it } from "vitest";
import { whatsappConfirmation, whatsappConfirmationSummary, whatsappFeedbackSummary } from "./appointmentWhatsApp";

const booked = {
  id: "n1",
  event: "booked",
  status: "Failed",
  sent_at: null,
  error_message: "Template was rejected.",
  whatsapp_message_id: null,
};

describe("whatsapp confirmation status", () => {
  it("uses the notice created with the appointment", () => {
    const notice = whatsappConfirmation({
      notifications: [booked, { ...booked, id: "n2", event: "confirmed", status: "Sent" }],
    });
    expect(notice?.event).toBe("booked");
    expect(whatsappConfirmationSummary(notice)).toBe("Failed");
  });

  it("marks a dry run so staff can see WhatsApp was not contacted", () => {
    expect(
      whatsappConfirmationSummary({
        ...booked,
        status: "Sent",
        whatsapp_message_id: "dry-run:notice-1",
      }),
    ).toBe("Sent (dry run)");
  });

  it("says when no confirmation has been recorded", () => {
    expect(whatsappConfirmationSummary(undefined)).toBe("Not recorded");
  });
});

describe("whatsapp feedback status", () => {
  it("shows a later delivery failure and a dry run", () => {
    expect(whatsappFeedbackSummary(null)).toBe("Not sent");
    expect(
      whatsappFeedbackSummary({ status: "Failed", whatsapp_message_id: "wamid.fail.later" }),
    ).toBe("Failed");
    expect(
      whatsappFeedbackSummary({ status: "Sent", whatsapp_message_id: "dry-run:feedback-1" }),
    ).toBe("Sent (dry run)");
  });
});
