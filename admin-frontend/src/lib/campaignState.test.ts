import { describe, expect, it } from "vitest";
import type { Campaign } from "../types";
import {
  CAMPAIGN_PAGE_SIZE,
  DRAFT_KEY,
  EMPTY_DRAFT,
  clearCampaignState,
  clearDraft,
  filterCampaigns,
  listStateFromParams,
  listStateToParams,
  loadDraft,
  persistDraftResult,
  rememberSectionLocation,
  saveDraft,
  sectionTarget,
  type KeyValueStore,
} from "./campaignState";

function memoryStore(): KeyValueStore & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => void data.set(key, value),
    removeItem: (key) => void data.delete(key),
  };
}

function campaign(index: number, status = "sent"): Campaign {
  return {
    id: `c${index}`,
    name: `Campaign ${index}`,
    campaign_type: "educational",
    message_text: null,
    content_id: null,
    whatsapp_template_id: "t1",
    audience_type: "all_opted_in",
    scheduled_at: null,
    status,
    created_at: "2026-10-23T10:00:00Z",
    failure_reason: null,
  };
}

const draft = {
  ...EMPTY_DRAFT,
  step: 3,
  campaignName: "Diwali hours",
  campaignType: "clinic_update",
  messageText: "Closed on 20 October",
  selectedTemplateId: "t1",
  selectedPatientIds: ["p1", "p2"],
  patientSearch: "asha",
};

describe("campaign list URL state", () => {
  it("round-trips search, status and page through the URL", () => {
    const params = listStateToParams({ q: " diwali ", status: "sent", page: 3 });
    expect(params.toString()).toBe("q=diwali&status=sent&page=3");
    expect(listStateFromParams(params)).toEqual({ q: "diwali", status: "sent", page: 3 });
  });

  it("ignores unknown statuses and invalid pages from a hand-edited URL", () => {
    expect(listStateFromParams(new URLSearchParams("status=hacked&page=-2"))).toEqual({ q: "", status: "", page: 1 });
    expect(listStateToParams({ q: "", status: "", page: 1 }).toString()).toBe("");
  });

  it("filters and paginates, clamping a page that no longer exists", () => {
    const items = [...Array.from({ length: CAMPAIGN_PAGE_SIZE + 5 }, (_, i) => campaign(i)), campaign(99, "draft")];
    const second = filterCampaigns(items, { q: "", status: "sent", page: 2 });
    expect(second.total).toBe(CAMPAIGN_PAGE_SIZE + 5);
    expect(second.rows).toHaveLength(5);
    expect(filterCampaigns(items, { q: "campaign 99", status: "", page: 1 }).rows.map((row) => row.id)).toEqual(["c99"]);
    expect(filterCampaigns(items, { q: "", status: "draft", page: 7 }).page).toBe(1);
  });
});

describe("returning to Campaigns from the sidebar", () => {
  it("goes back to the last campaigns page, including its filters", () => {
    const store = memoryStore();
    rememberSectionLocation(store, "/campaigns", "/campaigns?status=sent&page=2");
    rememberSectionLocation(store, "/campaigns", "/patients");
    expect(sectionTarget(store, "/campaigns", "/patients")).toBe("/campaigns?status=sent&page=2");
  });

  it("returns to a selected campaign, or the wizard only while a draft exists", () => {
    const store = memoryStore();
    rememberSectionLocation(store, "/campaigns", "/campaigns/abc");
    expect(sectionTarget(store, "/campaigns", "/appointments")).toBe("/campaigns/abc");
    rememberSectionLocation(store, "/campaigns", "/campaigns/new");
    expect(sectionTarget(store, "/campaigns", "/appointments")).toBe("/campaigns");
    saveDraft(store, draft);
    expect(sectionTarget(store, "/campaigns", "/appointments")).toBe("/campaigns/new");
  });

  it("links to the list when already inside Campaigns, and after state is cleared", () => {
    const store = memoryStore();
    rememberSectionLocation(store, "/campaigns", "/campaigns?q=x");
    expect(sectionTarget(store, "/campaigns", "/campaigns/new")).toBe("/campaigns");
    clearCampaignState(store);
    expect(sectionTarget(store, "/campaigns", "/patients")).toBe("/campaigns");
  });

  it("does not remember paths outside the section", () => {
    const store = memoryStore();
    rememberSectionLocation(store, "/campaigns", "/campaignsevil");
    expect(sectionTarget(store, "/campaigns", "/patients")).toBe("/campaigns");
  });
});

describe("unsent campaign draft", () => {
  it("survives navigating away and back, and a page refresh", () => {
    const store = memoryStore();
    saveDraft(store, draft);
    // A refresh or remount reads the same session storage.
    expect(loadDraft(store)).toEqual(draft);
  });

  it("keeps form values, recipients, and the recipient filter when the step changes", () => {
    const store = memoryStore();
    saveDraft(store, draft);
    saveDraft(store, { ...draft, step: 4, patientSearch: "pune", selectedPatientIds: ["p1", "p2", "p9"] });
    expect(loadDraft(store)).toMatchObject({
      step: 4,
      campaignName: "Diwali hours",
      patientSearch: "pune",
      selectedPatientIds: ["p1", "p2", "p9"],
    });
    expect(store.data.has(DRAFT_KEY)).toBe(true);
  });

  it("keeps a recipient filter even before a campaign name is entered", () => {
    const store = memoryStore();
    saveDraft(store, { ...EMPTY_DRAFT, patientSearch: "asha", step: 3 });
    expect(loadDraft(store)?.patientSearch).toBe("asha");
  });

  it("clears the unfinished draft after a successful save and returns to the campaigns list", () => {
    const store = memoryStore();
    rememberSectionLocation(store, "/campaigns", "/campaigns?status=sent&page=2");
    saveDraft(store, { ...draft, step: 5, selectedPatientIds: ["p1"], patientSearch: "asha" });
    rememberSectionLocation(store, "/campaigns", "/campaigns/new");
    persistDraftResult(store, { ...draft, step: 5, createdCampaignId: "c1" }, "success");
    // Landing on the saved campaign must not turn it into the next sidebar destination.
    rememberSectionLocation(store, "/campaigns", "/campaigns/c1");
    expect(loadDraft(store)).toBeNull();
    expect(sectionTarget(store, "/campaigns", "/patients")).toBe("/campaigns?status=sent&page=2");
    expect(store.data.get(DRAFT_KEY)).toBeUndefined();
  });

  it("keeps the draft, recipients, and filter when saving fails", () => {
    const store = memoryStore();
    const unsaved = {
      ...draft,
      step: 5,
      selectedPatientIds: ["p1", "p2"],
      patientSearch: "asha",
      createdCampaignId: "c1",
      createdSignature: "{\"name\":\"Diwali hours\"}",
    };
    rememberSectionLocation(store, "/campaigns", "/campaigns/new");
    persistDraftResult(store, { ...unsaved, token: "secret-token", file: "raw-bytes" } as never, "failure");
    expect(JSON.parse(store.data.get(DRAFT_KEY) ?? "{}").step).toBe(5);
    expect(loadDraft(store)).toEqual({ ...unsaved, step: 4 });
    expect(sectionTarget(store, "/campaigns", "/patients")).toBe("/campaigns/new");
    const raw = store.data.get(DRAFT_KEY) ?? "";
    expect(raw).not.toContain("secret-token");
    expect(raw).not.toContain("raw-bytes");
  });

  it("comes back on Preview, never on the Send step", () => {
    const store = memoryStore();
    saveDraft(store, { ...draft, step: 5, whenAt: "2026-10-30T10:00" });
    expect(loadDraft(store)?.step).toBe(4);
  });

  it("stores only known draft fields, never tokens or other values", () => {
    const store = memoryStore();
    saveDraft(store, { ...draft, token: "secret-token", access_token: "abc", file: {} } as never);
    const raw = store.data.get(DRAFT_KEY) ?? "";
    expect(raw).not.toContain("secret-token");
    expect(Object.keys(JSON.parse(raw)).sort()).toEqual(Object.keys(EMPTY_DRAFT).sort());
  });

  it("clears on discard, and an empty form saves nothing", () => {
    const store = memoryStore();
    saveDraft(store, draft);
    clearDraft(store);
    expect(loadDraft(store)).toBeNull();
    saveDraft(store, EMPTY_DRAFT);
    expect(store.data.has(DRAFT_KEY)).toBe(false);
  });

  it("drops corrupted storage instead of failing", () => {
    const store = memoryStore();
    store.setItem(DRAFT_KEY, "{not json");
    expect(loadDraft(store)).toBeNull();
    expect(store.data.has(DRAFT_KEY)).toBe(false);
  });

  it("is cleared on sign-out along with the remembered location", () => {
    const store = memoryStore();
    saveDraft(store, draft);
    rememberSectionLocation(store, "/campaigns", "/campaigns/new");
    clearCampaignState(store);
    expect(store.data.size).toBe(0);
  });
});
