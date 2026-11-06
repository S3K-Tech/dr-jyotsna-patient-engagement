import { describe, expect, it } from "vitest";
import { combinedFaqAnswer, savedFaqAnswer } from "./faqAnswer";

describe("combinedFaqAnswer", () => {
  it("keeps summary and read more in that order", () => {
    expect(combinedFaqAnswer("Short summary.", "The longer explanation.")).toBe(
      "Short summary.\n\nThe longer explanation.",
    );
  });

  it("uses a single section when the other is empty", () => {
    expect(combinedFaqAnswer("Only summary.", "")).toBe("Only summary.");
    expect(combinedFaqAnswer("", "Only read more.")).toBe("Only read more.");
  });

  it("shows the complete saved answer on the review card", () => {
    expect(savedFaqAnswer({
      summary: "Ear pain has several possible causes.",
      read_more: "Do not put cotton buds into the ear. Arrange an ENT review if pain continues.",
      answer: "Ear pain has several possible causes.\n\nDo not put cotton buds into the ear. Arrange an ENT review if pain continues.",
    })).toBe(
      "Ear pain has several possible causes.\n\nDo not put cotton buds into the ear. Arrange an ENT review if pain continues.",
    );
  });

  it("does not split a legacy answer that has no separate sections", () => {
    const legacy = "One block that must stay together\n\nEven with a blank line.";
    expect(combinedFaqAnswer("", "", legacy)).toBe(legacy);
  });
});
