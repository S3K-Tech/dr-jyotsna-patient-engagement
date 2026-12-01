import { describe, expect, it } from "vitest";
import { dateSeparator, displayName } from "./conversationTime";

describe("conversation display helpers", () => {
  it("uses the phone when the patient name is missing", () => {
    expect(displayName("", "+919800000000")).toBe("+919800000000");
    expect(displayName("WhatsApp contact", "+919800000000")).toBe("+919800000000");
    expect(displayName("Meera Shah", "+919800000000")).toBe("Meera Shah");
  });

  it("inserts a date separator when the day changes", () => {
    expect(dateSeparator("2026-12-01T10:00:00", "2026-12-01T08:00:00")).toBeNull();
    expect(dateSeparator("2026-12-01T10:00:00", "2026-11-30T22:00:00")).toBeTruthy();
  });
});
