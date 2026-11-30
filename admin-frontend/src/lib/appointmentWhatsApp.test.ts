import { describe, expect, it } from "vitest";
import { whatsappConfirmation, whatsappConfirmationSummary } from "./appointmentWhatsApp";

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
