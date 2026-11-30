import type { Campaign } from "../types";
import { EMPTY_FILTERS, sanitizeFilters, type AudienceFilters } from "./audienceSelection";

/** The subset of Storage the helpers use, so tests can pass an in-memory store. */
export type KeyValueStore = Pick<Storage, "getItem" | "setItem" | "removeItem">;

// ─── Campaign list: shareable state lives in the URL ─────────────────────────

export const CAMPAIGN_PAGE_SIZE = 20;
export const CAMPAIGN_STATUSES = ["draft", "scheduled", "sending", "sent", "failed", "cancelled"] as const;

export type CampaignListState = { q: string; status: string; page: number };

export const EMPTY_LIST_STATE: CampaignListState = { q: "", status: "", page: 1 };

export function listStateFromParams(params: URLSearchParams): CampaignListState {
  const status = params.get("status") ?? "";
  const page = Number(params.get("page"));
  return {
    q: (params.get("q") ?? "").trim(),
    status: (CAMPAIGN_STATUSES as readonly string[]).includes(status) ? status : "",
    page: Number.isInteger(page) && page > 1 ? page : 1,
  };
}

export function listStateToParams(state: CampaignListState): URLSearchParams {
  const params = new URLSearchParams();
  if (state.q.trim()) params.set("q", state.q.trim());
  if (state.status) params.set("status", state.status);
  if (state.page > 1) params.set("page", String(state.page));
  return params;
}

export function filterCampaigns(items: Campaign[], state: CampaignListState) {
  const needle = state.q.trim().toLowerCase();
  const matches = items.filter(
    (item) => (!state.status || item.status === state.status) && (!needle || item.name.toLowerCase().includes(needle)),
  );
  const pages = Math.max(1, Math.ceil(matches.length / CAMPAIGN_PAGE_SIZE));
  const page = Math.min(state.page, pages);
  const start = (page - 1) * CAMPAIGN_PAGE_SIZE;
  return { rows: matches.slice(start, start + CAMPAIGN_PAGE_SIZE), total: matches.length, page, pages };
}

// ─── Last place visited in a section, so the sidebar returns there ───────────

const LOCATION_PREFIX = "lastLocation:";
/** Filtered campaigns list, kept even while the wizard or a campaign detail page is open. */
const LIST_LOCATION_KEY = "lastLocation:/campaigns:list";
/**
 * Set after a campaign is successfully saved. Stops the detail page of that campaign
 * from becoming the next sidebar destination. Cleared once the user opens the list or wizard.
 */
const SUPPRESS_DEEP_KEY = "campaigns:deferDeepLocation";

function isRememberedLocation(section: string, location: string) {
  return location === section || location.startsWith(`${section}/`) || location.startsWith(`${section}?`);
}

function isCampaignListLocation(location: string) {
  return location === "/campaigns" || location.startsWith("/campaigns?");
}

function isWizardLocation(location: string) {
  return location === "/campaigns/new" || location.startsWith("/campaigns/new?") || location.startsWith("/campaigns/new#");
}

function campaignListLocation(store: KeyValueStore): string {
  const saved = store.getItem(LIST_LOCATION_KEY);
  return saved && isCampaignListLocation(saved) ? saved : "/campaigns";
}

export function rememberSectionLocation(store: KeyValueStore, section: string, location: string) {
  if (!isRememberedLocation(section, location)) return;
  if (section === "/campaigns") {
    if (isCampaignListLocation(location)) {
      store.setItem(LIST_LOCATION_KEY, location);
      store.removeItem(SUPPRESS_DEEP_KEY);
    } else if (isWizardLocation(location)) {
      store.removeItem(SUPPRESS_DEEP_KEY);
    } else if (store.getItem(SUPPRESS_DEEP_KEY)) {
      return;
    }
  }
  store.setItem(LOCATION_PREFIX + section, location);
}

/** Where the sidebar link for a section should go. Inside the section it goes to the section root. */
export function sectionTarget(store: KeyValueStore, section: string, currentPath: string): string {
  if (currentPath === section || currentPath.startsWith(`${section}/`)) return section;
  const saved = store.getItem(LOCATION_PREFIX + section);
  if (!saved || !isRememberedLocation(section, saved)) return section;
  // An empty wizard is the Create starting point, reached from the list — not a place to reopen.
  if (section === "/campaigns" && isWizardLocation(saved) && !loadDraft(store)) return campaignListLocation(store);
  return saved;
}

export function forgetSectionLocation(store: KeyValueStore, section: string) {
  store.removeItem(LOCATION_PREFIX + section);
  if (section === "/campaigns") {
    store.removeItem(LIST_LOCATION_KEY);
    store.removeItem(SUPPRESS_DEEP_KEY);
  }
}

// ─── Unsent campaign draft: session storage, never sent or submitted on restore ───

export const DRAFT_KEY = "campaignDraft:v1";
const SEND_STEP = 5;

export type CampaignDraft = {
  step: number;
  campaignName: string;
  campaignType: string;
  messageText: string;
  contentMode: "none" | "library" | "upload";
  mediaKind: "none" | "image" | "video";
  selectedContentId: string;
  selectedTemplateId: string;
  selectedPatientIds: string[];
  patientSearch: string;
  selectionMode: "manual" | "matching";
  excludedPatientIds: string[];
  audienceFilters: AudienceFilters;
  whenAt: string;
  /** A campaign row already created from exactly this payload, so a retried send does not create a duplicate. */
  createdCampaignId: string;
  createdSignature: string;
};

export const EMPTY_DRAFT: CampaignDraft = {
  step: 0,
  campaignName: "",
  campaignType: "",
  messageText: "",
  contentMode: "none",
  mediaKind: "none",
  selectedContentId: "",
  selectedTemplateId: "",
  selectedPatientIds: [],
  patientSearch: "",
  selectionMode: "manual",
  excludedPatientIds: [],
  audienceFilters: EMPTY_FILTERS,
  whenAt: "",
  createdCampaignId: "",
  createdSignature: "",
};

const text = (value: unknown, max = 2000) => (typeof value === "string" ? value.slice(0, max) : "");

function filtersAreDefault(filters: AudienceFilters): boolean {
  return (
    filters.search === "" &&
    filters.optedInOnly &&
    filters.activeOnly &&
    filters.segment === "" &&
    filters.registeredFrom === "" &&
    filters.registeredTo === "" &&
    filters.lastVisitFrom === "" &&
    filters.lastVisitTo === "" &&
    filters.appointment === ""
  );
}

/** Copies only known fields, so nothing else (tokens, credentials, files) can end up in storage. */
export function sanitizeDraft(value: unknown): CampaignDraft {
  const raw = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const step = Number(raw.step);
  const mode = raw.contentMode === "library" || raw.contentMode === "upload" ? raw.contentMode : "none";
  const mediaKind =
    raw.mediaKind === "image" || raw.mediaKind === "video"
      ? raw.mediaKind
      : mode === "none"
        ? "none"
        : "image";
  return {
    step: Number.isInteger(step) ? Math.max(0, Math.min(step, SEND_STEP)) : 0,
    campaignName: text(raw.campaignName, 255),
    campaignType: text(raw.campaignType, 64),
    messageText: text(raw.messageText, 600),
    contentMode: mode,
    mediaKind,
    selectedContentId: text(raw.selectedContentId, 64),
    selectedTemplateId: text(raw.selectedTemplateId, 64),
    selectedPatientIds: Array.isArray(raw.selectedPatientIds)
      ? raw.selectedPatientIds.filter((item): item is string => typeof item === "string").slice(0, 1000)
      : [],
    patientSearch: text(raw.patientSearch, 120),
    selectionMode: raw.selectionMode === "matching" ? "matching" : "manual",
    excludedPatientIds: Array.isArray(raw.excludedPatientIds)
      ? raw.excludedPatientIds.filter((item): item is string => typeof item === "string").slice(0, 1000)
      : [],
    audienceFilters: sanitizeFilters(raw.audienceFilters),
    whenAt: text(raw.whenAt, 32),
    createdCampaignId: text(raw.createdCampaignId, 64),
    createdSignature: text(raw.createdSignature, 20000),
  };
}

export function isDraftEmpty(draft: CampaignDraft): boolean {
  return (
    !draft.campaignName.trim() &&
    !draft.campaignType &&
    !draft.messageText.trim() &&
    !draft.selectedContentId &&
    !draft.selectedTemplateId &&
    draft.selectedPatientIds.length === 0 &&
    draft.selectionMode === "manual" &&
    draft.excludedPatientIds.length === 0 &&
    !draft.patientSearch.trim() &&
    filtersAreDefault(draft.audienceFilters) &&
    !draft.whenAt.trim() &&
    draft.contentMode === "none" &&
    draft.mediaKind === "none" &&
    !draft.createdCampaignId
  );
}

export function saveDraft(store: KeyValueStore, draft: CampaignDraft) {
  const clean = sanitizeDraft(draft);
  if (isDraftEmpty(clean)) {
    store.removeItem(DRAFT_KEY);
    return;
  }
  store.setItem(DRAFT_KEY, JSON.stringify(clean));
}

/**
 * The saved draft, or null. A draft saved on the final Send step comes back on Preview,
 * so returning to the page can never leave the admin one accidental click from sending.
 */
export function loadDraft(store: KeyValueStore): CampaignDraft | null {
  const saved = store.getItem(DRAFT_KEY);
  if (!saved) return null;
  try {
    const draft = sanitizeDraft(JSON.parse(saved));
    if (isDraftEmpty(draft)) return null;
    return { ...draft, step: Math.min(draft.step, SEND_STEP - 1) };
  } catch {
    store.removeItem(DRAFT_KEY);
    return null;
  }
}

export function clearDraft(store: KeyValueStore) {
  store.removeItem(DRAFT_KEY);
}

/**
 * Success drops the unfinished draft and returns later Campaigns visits to the list.
 * Failure writes the draft back, including recipient choices and the recipient filter.
 * Moving between steps only uses saveDraft, so it never takes the success path.
 */
export function persistDraftResult(store: KeyValueStore, draft: CampaignDraft, result: "success" | "failure") {
  if (result === "failure") {
    saveDraft(store, draft);
    return;
  }
  clearDraft(store);
  store.setItem(SUPPRESS_DEEP_KEY, "1");
  store.setItem(LOCATION_PREFIX + "/campaigns", campaignListLocation(store));
}

export function clearCampaignState(store: KeyValueStore) {
  clearDraft(store);
  forgetSectionLocation(store, "/campaigns");
}
