/** Two clinic sites. Missing stored values display as New Clinic. */

export const CLINIC_LOCATIONS = [
  { id: "old_clinic", label: "Old Clinic" },
  { id: "new_clinic", label: "New Clinic" },
] as const;

export type ClinicLocationId = (typeof CLINIC_LOCATIONS)[number]["id"];

export const DEFAULT_CLINIC_LOCATION: ClinicLocationId = "new_clinic";

const KNOWN = new Set<string>(CLINIC_LOCATIONS.map((item) => item.id));

export function appointmentClinicLane(appointment: { clinic_location?: string | null }): ClinicLocationId {
  const value = (appointment.clinic_location || "").trim();
  if (KNOWN.has(value)) return value as ClinicLocationId;
  return DEFAULT_CLINIC_LOCATION;
}

export function clinicLocationLabel(id: ClinicLocationId): string {
  return CLINIC_LOCATIONS.find((item) => item.id === id)?.label ?? id;
}

export function locationLaneBox(
  lane: ClinicLocationId,
  column: number,
  columnCount: number,
): { left: string; width: string } {
  const index = Math.max(0, CLINIC_LOCATIONS.findIndex((item) => item.id === lane));
  const laneWidth = 100 / CLINIC_LOCATIONS.length;
  return {
    left: `calc(${index * laneWidth}% + ${(column / columnCount) * laneWidth}% + 3px)`,
    width: `calc(${laneWidth / columnCount}% - 6px)`,
  };
}
