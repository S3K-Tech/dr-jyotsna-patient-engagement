import { describe, expect, it } from "vitest";
import { cardNotes } from "./appointmentCardNotes";

describe("calendar card notes", () => {
  it("shows surgery notes and hides empty notes", () => {
    expect(cardNotes({ appointment_type: "surgery", notes: "Bring CT films" }, false)).toBe("Bring CT films");
    expect(cardNotes({ appointment_type: "surgery", notes: "   " }, false)).toBe("");
    expect(cardNotes({ appointment_type: "surgery", notes: "" }, true)).toBe("");
  });

  it("shows other visit notes only when the card has space", () => {
    expect(cardNotes({ appointment_type: "ent_consultation", notes: "Sinus review" }, false)).toBe("");
    expect(cardNotes({ appointment_type: "ent_consultation", notes: "Sinus review" }, true)).toBe("Sinus review");
  });
});
