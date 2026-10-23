import type { Patient } from "../types";

export const PAGE_SIZE = 50;
export const MAX_AGE = 130;
export const UNKNOWN = "unknown";

export type PatientFilters = {
  opt_in: string;
  status: string;
  gender: string;
  city: string;
  age_min: string;
  age_max: string;
  age_unknown: boolean;
};

export const EMPTY_FILTERS: PatientFilters = {
  opt_in: "",
  status: "",
  gender: "",
  city: "",
  age_min: "",
  age_max: "",
  age_unknown: false,
};

const TEXT_KEYS = ["opt_in", "status", "gender", "city", "age_min", "age_max"] as const;

export const OPT_IN_LABELS: Record<string, string> = {
  opted_in: "Opted in",
  opted_out: "Opted out",
  missing: "No active opt-in",
};

export const GENDER_LABELS: Record<string, string> = {
  female: "Female",
  male: "Male",
  transgender: "Transgender",
  other: "Other",
  [UNKNOWN]: "Not recorded",
};

export const STATUS_LABELS: Record<string, string> = {
  active: "Active",
  inactive: "Inactive",
};

export function filtersFromParams(params: URLSearchParams): PatientFilters {
  const filters: PatientFilters = { ...EMPTY_FILTERS };
  for (const key of TEXT_KEYS) filters[key] = params.get(key)?.trim() ?? "";
  filters.age_unknown = params.get("age_unknown") === "true";
  if (filters.age_unknown) {
    filters.age_min = "";
    filters.age_max = "";
  }
  return filters;
}

export function pageFromParams(params: URLSearchParams): number {
  const page = Number(params.get("page"));
  return Number.isInteger(page) && page > 1 ? page : 1;
}

/** Parameters for both the page URL and the /api/patients request. */
export function filtersToParams(filters: PatientFilters, search = "", page = 1): URLSearchParams {
  const params = new URLSearchParams();
  if (search.trim()) params.set("search", search.trim());
  for (const key of TEXT_KEYS) {
    if (filters.age_unknown && (key === "age_min" || key === "age_max")) continue;
    const value = filters[key].trim();
    if (value) params.set(key, value);
  }
  if (filters.age_unknown) params.set("age_unknown", "true");
  if (page > 1) params.set("page", String(page));
  return params;
}

export function apiParams(filters: PatientFilters, search: string, page: number): URLSearchParams {
  const params = filtersToParams(filters, search);
  params.set("limit", String(PAGE_SIZE));
  params.set("offset", String((page - 1) * PAGE_SIZE));
  return params;
}

function parseAge(value: string): number | null | "invalid" {
  if (!value.trim()) return null;
  if (!/^\d{1,3}$/.test(value.trim())) return "invalid";
  const years = Number(value);
  return years > MAX_AGE ? "invalid" : years;
}

export function validateFilters(filters: PatientFilters): string {
  if (filters.age_unknown) return "";
  const min = parseAge(filters.age_min);
  const max = parseAge(filters.age_max);
  if (min === "invalid" || max === "invalid") return `Ages must be whole numbers from 0 to ${MAX_AGE}.`;
  if (min !== null && max !== null && min > max) return "Minimum age cannot be greater than maximum age.";
  return "";
}

export type FilterChip = { key: string; label: string; clear: Partial<PatientFilters> };

export function activeChips(filters: PatientFilters): FilterChip[] {
  const chips: FilterChip[] = [];
  if (filters.age_unknown) {
    chips.push({ key: "age", label: "Age: not recorded", clear: { age_unknown: false } });
  } else if (filters.age_min || filters.age_max) {
    const label = filters.age_min && filters.age_max
      ? `Age: ${filters.age_min}–${filters.age_max}`
      : filters.age_min
        ? `Age: ${filters.age_min} or older`
        : `Age: ${filters.age_max} or younger`;
    chips.push({ key: "age", label, clear: { age_min: "", age_max: "" } });
  }
  if (filters.gender) {
    chips.push({ key: "gender", label: `Gender: ${GENDER_LABELS[filters.gender] ?? filters.gender}`, clear: { gender: "" } });
  }
  if (filters.city) {
    chips.push({ key: "city", label: `City: ${filters.city === UNKNOWN ? "Not recorded" : filters.city}`, clear: { city: "" } });
  }
  if (filters.opt_in) {
    chips.push({ key: "opt_in", label: `WhatsApp: ${OPT_IN_LABELS[filters.opt_in] ?? filters.opt_in}`, clear: { opt_in: "" } });
  }
  if (filters.status) {
    chips.push({ key: "status", label: `Status: ${STATUS_LABELS[filters.status] ?? filters.status}`, clear: { status: "" } });
  }
  return chips;
}

export function activeFilterCount(filters: PatientFilters): number {
  return activeChips(filters).length;
}

export function genderLabel(value: string | null): string | null {
  if (!value) return null;
  return GENDER_LABELS[value] ?? value;
}

export function formatRecordedDate(value: string): string {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** The age as recorded, with the date it applied to. Never presented as a current or computed age. */
export function ageText(patient: Pick<Patient, "age" | "age_recorded_on">): string | null {
  if (patient.age === null || patient.age === undefined) return null;
  const years = `${patient.age} ${patient.age === 1 ? "year" : "years"}`;
  return patient.age_recorded_on ? `${years} (as of ${formatRecordedDate(patient.age_recorded_on)})` : years;
}

export function pageRange(page: number, total: number): { first: number; last: number; pages: number } {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (total === 0) return { first: 0, last: 0, pages };
  const first = (page - 1) * PAGE_SIZE + 1;
  return { first, last: Math.min(page * PAGE_SIZE, total), pages };
}
