/** Recipient selection kept in the wizard. Select-all is a mode, not a list of every patient id. */

export const AUDIENCE_PAGE_SIZE = 25;

export type AudienceFilters = {
  search: string;
  optedInOnly: boolean;
  activeOnly: boolean;
  segment: string;
  registeredFrom: string;
  registeredTo: string;
  lastVisitFrom: string;
  lastVisitTo: string;
  appointment: "" | "upcoming" | "none";
};

export const EMPTY_FILTERS: AudienceFilters = {
  search: "",
  optedInOnly: true,
  activeOnly: true,
  segment: "",
  registeredFrom: "",
  registeredTo: "",
  lastVisitFrom: "",
  lastVisitTo: "",
  appointment: "",
};

export type RecipientSelection =
  | { mode: "manual"; ids: string[] }
  | { mode: "matching"; excludedIds: string[] };

export function uniqueIds(ids: string[]): string[] {
  const seen = new Set<string>();
  const unique: string[] = [];
  for (const id of ids) {
    if (!id || seen.has(id)) continue;
    seen.add(id);
    unique.push(id);
  }
  return unique;
}

export function deselectAll(): RecipientSelection {
  return { mode: "manual", ids: [] };
}

export function selectAllMatching(): RecipientSelection {
  return { mode: "matching", excludedIds: [] };
}

export function isSelected(selection: RecipientSelection, id: string): boolean {
  if (selection.mode === "manual") return selection.ids.includes(id);
  return !selection.excludedIds.includes(id);
}

/** Checking a row never inserts the same id twice. Unchecking removes every copy. */
export function togglePatient(selection: RecipientSelection, id: string): RecipientSelection {
  if (!id) return selection;
  if (selection.mode === "manual") {
    return selection.ids.includes(id)
      ? { mode: "manual", ids: selection.ids.filter((item) => item !== id) }
      : { mode: "manual", ids: uniqueIds([...selection.ids, id]) };
  }
  return selection.excludedIds.includes(id)
    ? { mode: "matching", excludedIds: selection.excludedIds.filter((item) => item !== id) }
    : { mode: "matching", excludedIds: uniqueIds([...selection.excludedIds, id]) };
}

export function selectionFromDraft(draft: {
  selectionMode: "manual" | "matching";
  selectedPatientIds: string[];
  excludedPatientIds: string[];
}): RecipientSelection {
  if (draft.selectionMode === "matching") {
    return { mode: "matching", excludedIds: uniqueIds(draft.excludedPatientIds) };
  }
  return { mode: "manual", ids: uniqueIds(draft.selectedPatientIds) };
}

export function selectionPayload(selection: RecipientSelection, filters: AudienceFilters) {
  return {
    mode: selection.mode,
    patient_ids: selection.mode === "manual" ? uniqueIds(selection.ids) : [],
    excluded_patient_ids: selection.mode === "matching" ? uniqueIds(selection.excludedIds) : [],
    filters: {
      search: filters.search.trim(),
      opted_in_only: filters.optedInOnly,
      active_only: filters.activeOnly,
      segment: filters.segment || null,
      registered_from: filters.registeredFrom || null,
      registered_to: filters.registeredTo || null,
      last_visit_from: filters.lastVisitFrom || null,
      last_visit_to: filters.lastVisitTo || null,
      appointment: filters.appointment || null,
    },
  };
}

export function sanitizeFilters(value: unknown): AudienceFilters {
  const raw = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const appointment = raw.appointment === "upcoming" || raw.appointment === "none" ? raw.appointment : "";
  return {
    search: typeof raw.search === "string" ? raw.search.slice(0, 120) : "",
    optedInOnly: raw.optedInOnly !== false,
    activeOnly: raw.activeOnly !== false,
    segment: typeof raw.segment === "string" ? raw.segment.slice(0, 64) : "",
    registeredFrom: dateOnly(raw.registeredFrom),
    registeredTo: dateOnly(raw.registeredTo),
    lastVisitFrom: dateOnly(raw.lastVisitFrom),
    lastVisitTo: dateOnly(raw.lastVisitTo),
    appointment,
  };
}

function dateOnly(value: unknown): string {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : "";
}
