import { describe, expect, it } from "vitest";
import { appointmentTone, visitSurface } from "./appointmentAppearance";

describe("appointment colours", () => {
  it("groups the visit types into a small pastel palette", () => {
    expect(appointmentTone("ent_consultation")).toBe("consultation");
    expect(appointmentTone("opd_consultation")).toBe("consultation");
    expect(appointmentTone("rhinoplasty_consultation")).toBe("rhinoplasty");
    expect(appointmentTone("rhinoplasty_simulation")).toBe("rhinoplasty");
    expect(appointmentTone("surgery")).toBe("surgery");
    expect(appointmentTone("follow_up")).toBe("followUp");
    expect(appointmentTone("post_op_visit")).toBe("followUp");
    expect(appointmentTone("audiogram")).toBe("audiogram");
    expect(appointmentTone("allergy_test")).toBe("diagnostic");
    expect(appointmentTone("hearing_aid_trial")).toBe("hearingAid");
    expect(appointmentTone("audiogram")).not.toBe(appointmentTone("hearing_aid_trial"));
    expect(appointmentTone("other")).toBe("other");
  });

  it("lets a cancelled visit keep the muted surface", () => {
    const cancelled = visitSurface("surgery", "cancelled", true);
    expect(cancelled).toContain("bg-[#ebe8e2]");
    expect(cancelled).not.toContain("bg-[#c5dff3]");
    expect(visitSurface("surgery", "scheduled", false)).toContain("bg-[#c5dff3]");
    expect(visitSurface("audiogram", "scheduled", false)).toContain("bg-[#bfe3e8]");
    expect(visitSurface("hearing_aid_trial", "scheduled", false)).toContain("bg-[#f0d4a0]");
    expect(visitSurface("audiogram", "scheduled", false)).not.toBe(visitSurface("hearing_aid_trial", "scheduled", false));
    expect(visitSurface("follow_up", "completed", false)).toContain("border-dashed");
    expect(visitSurface("follow_up", "scheduled", false)).not.toContain("border-dashed");
  });
});
