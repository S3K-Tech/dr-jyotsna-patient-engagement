import { describe, expect, it } from "vitest";
import { appointmentClinicLane, locationLaneBox } from "./clinicLocations";

describe("clinic location lanes", () => {
  it("treats missing location as New Clinic without inventing a stored value", () => {
    expect(appointmentClinicLane({})).toBe("new_clinic");
    expect(appointmentClinicLane({ clinic_location: "" })).toBe("new_clinic");
    expect(appointmentClinicLane({ clinic_location: "old_clinic" })).toBe("old_clinic");
    expect(appointmentClinicLane({ clinic_location: "new_clinic" })).toBe("new_clinic");
  });

  it("places each visit in one clinic half", () => {
    expect(locationLaneBox("old_clinic", 0, 1).left).toContain("0%");
    expect(locationLaneBox("new_clinic", 0, 1).left).toContain("50%");
    expect(locationLaneBox("old_clinic", 0, 1).width).toContain("50%");
    expect(locationLaneBox("new_clinic", 0, 1).width).not.toContain("100%");
  });
});
