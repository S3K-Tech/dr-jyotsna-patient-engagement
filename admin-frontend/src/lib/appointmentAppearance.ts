import { cancelledSurface } from "../components/CancelledAppointment";

/** Shared pastel groups. Cancelled and former-time visits do not use these. */
export type AppointmentTone = "consultation" | "rhinoplasty" | "surgery" | "followUp" | "diagnostic" | "other";

export const TONE_CLASS: Record<AppointmentTone, string> = {
  consultation: "border-[#e6e1d8] bg-[#fbfaf7] text-ink",
  rhinoplasty: "border-[#f3c9d6] bg-[#fdeef3] text-ink",
  surgery: "border-[#c9dff5] bg-[#eaf4fc] text-ink",
  followUp: "border-[#c6e7d4] bg-[#eef8f2] text-ink",
  diagnostic: "border-[#ddd0ef] bg-[#f6f1fb] text-ink",
  other: "border-[#e3d9cb] bg-[#f6f1e8] text-ink",
};

/** Left rail on a visit card. Kept separate from the pastel border so completed dashes stay intact. */
export const ACCENT_BAR: Record<AppointmentTone, string> = {
  consultation: "bg-[#9a9184]",
  rhinoplasty: "bg-[#e09aaf]",
  surgery: "bg-[#7eb4dc]",
  followUp: "bg-[#7dcaa6]",
  diagnostic: "bg-[#b9a4dc]",
  other: "bg-[#c9b59a]",
};

export function visitAccent(type: string, cancelled: boolean): string {
  if (cancelled) return "bg-[#c8c2b8]";
  return ACCENT_BAR[appointmentTone(type)];
}

export const SWATCH_CLASS: Record<AppointmentTone, string> = {
  consultation: "border-[#e6e1d8] bg-[#fbfaf7]",
  rhinoplasty: "border-[#f3c9d6] bg-[#fdeef3]",
  surgery: "border-[#c9dff5] bg-[#eaf4fc]",
  followUp: "border-[#c6e7d4] bg-[#eef8f2]",
  diagnostic: "border-[#ddd0ef] bg-[#f6f1fb]",
  other: "border-[#e3d9cb] bg-[#f6f1e8]",
};

export const CALENDAR_LEGEND: Array<{ tone: AppointmentTone; label: string }> = [
  { tone: "consultation", label: "ENT consultation" },
  { tone: "rhinoplasty", label: "Rhinoplasty" },
  { tone: "surgery", label: "Surgery" },
  { tone: "followUp", label: "Follow-up" },
  { tone: "diagnostic", label: "Tests and trials" },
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
    case "allergy_test":
    case "hearing_aid_trial":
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
