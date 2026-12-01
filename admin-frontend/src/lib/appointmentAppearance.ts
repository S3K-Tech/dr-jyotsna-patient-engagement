import { cancelledSurface } from "../components/CancelledAppointment";

/** Shared pastel groups. Cancelled and former-time visits do not use these. */
export type AppointmentTone =
  | "consultation"
  | "rhinoplasty"
  | "surgery"
  | "followUp"
  | "diagnostic"
  | "audiogram"
  | "hearingAid"
  | "other";

export const TONE_CLASS: Record<AppointmentTone, string> = {
  consultation: "border-[#cfc4b4] bg-[#efe6d8] text-ink",
  rhinoplasty: "border-[#e39aaf] bg-[#f4c9d6] text-ink",
  surgery: "border-[#7eb4dc] bg-[#c5dff3] text-ink",
  followUp: "border-[#74c49a] bg-[#c8ead6] text-ink",
  diagnostic: "border-[#b39ad4] bg-[#ddd0ef] text-ink",
  audiogram: "border-[#5aa8b4] bg-[#bfe3e8] text-ink",
  hearingAid: "border-[#d4a04a] bg-[#f0d4a0] text-ink",
  other: "border-[#c4ad8c] bg-[#e6d5b8] text-ink",
};

/** Left rail on a visit card. Kept separate from the pastel border so completed dashes stay intact. */
export const ACCENT_BAR: Record<AppointmentTone, string> = {
  consultation: "bg-[#7a7164]",
  rhinoplasty: "bg-[#c45f7e]",
  surgery: "bg-[#4a8fc4]",
  followUp: "bg-[#3d9a6e]",
  diagnostic: "bg-[#8a6cbc]",
  audiogram: "bg-[#2f7f8c]",
  hearingAid: "bg-[#b07820]",
  other: "bg-[#a07848]",
};

export function visitAccent(type: string, cancelled: boolean): string {
  if (cancelled) return "bg-[#c8c2b8]";
  return ACCENT_BAR[appointmentTone(type)];
}

export const SWATCH_CLASS: Record<AppointmentTone, string> = {
  consultation: "border-[#cfc4b4] bg-[#efe6d8]",
  rhinoplasty: "border-[#e39aaf] bg-[#f4c9d6]",
  surgery: "border-[#7eb4dc] bg-[#c5dff3]",
  followUp: "border-[#74c49a] bg-[#c8ead6]",
  diagnostic: "border-[#b39ad4] bg-[#ddd0ef]",
  audiogram: "border-[#5aa8b4] bg-[#bfe3e8]",
  hearingAid: "border-[#d4a04a] bg-[#f0d4a0]",
  other: "border-[#c4ad8c] bg-[#e6d5b8]",
};

export const CALENDAR_LEGEND: Array<{ tone: AppointmentTone; label: string }> = [
  { tone: "consultation", label: "ENT consultation" },
  { tone: "rhinoplasty", label: "Rhinoplasty" },
  { tone: "surgery", label: "Surgery" },
  { tone: "followUp", label: "Follow-up" },
  { tone: "audiogram", label: "Audiogram" },
  { tone: "hearingAid", label: "Hearing aid trial" },
  { tone: "diagnostic", label: "Allergy test" },
  { tone: "other", label: "Other" },
];

export function appointmentTone(type: string): AppointmentTone {
  switch (type) {
    case "ent_consultation":
    case "consultation":
    case "opd_consultation":
      return "consultation";
    case "rhinoplasty_consultation":
    case "rhinoplasty_simulation":
      return "rhinoplasty";
    case "surgery":
      return "surgery";
    case "follow_up":
    case "post_op_visit":
      return "followUp";
    case "audiogram":
      return "audiogram";
    case "hearing_aid_trial":
      return "hearingAid";
    case "allergy_test":
      return "diagnostic";
    default:
      return "other";
  }
}

export function visitSurface(type: string, status: string, cancelled: boolean): string {
  if (cancelled) return cancelledSurface;
  const tone = TONE_CLASS[appointmentTone(type)];
  if (status === "completed") return `${tone} border-dashed`;
  return tone;
}

export function typeSwatchClass(type: string, cancelled = false): string {
  if (cancelled) return "border-[#ddd8d0] bg-[#ebe8e2]";
  return SWATCH_CLASS[appointmentTone(type)];
}
