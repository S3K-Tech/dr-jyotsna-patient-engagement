import { describe, expect, it } from "vitest";
import { combinedFaqAnswer } from "./faqAnswer";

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

  it("does not split a legacy answer that has no separate sections", () => {
    const legacy = "One block that must stay together\n\nEven with a blank line.";
    expect(combinedFaqAnswer("", "", legacy)).toBe(legacy);
  });
});
