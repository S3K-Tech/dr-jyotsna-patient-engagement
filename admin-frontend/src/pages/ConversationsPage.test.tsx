import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { ConversationOverview } from "../types";

const overview: ConversationOverview = {
  faq_conversations: 2,
  resolved_automatically: 2,
  needs_attention: 1,
  human_conversations: 1,
  resolved: 0,
  active_today: 3,
  new_today: 1,
  incoming_today: 4,
  awaiting_staff_reply: 2,
  resolved_today: 0,
  today_items: [
    {
      id: "conv-1",
      patient_name: "Meera Shah",
      patient_phone: "+919876543210",
      last_message: "I can't breathe",
      last_message_at: "2026-11-30T10:00:00Z",
      attention_required: true,
      unread: true,
    },
  ],
  attention_items: [
    {
      id: "conv-1",
      patient_name: "Meera Shah",
      patient_phone: "+919876543210",
      reason: "emergency",
      reason_label: "Possible emergency",
      last_message: "I can't breathe",
      last_message_at: "2026-11-30T10:00:00Z",
      attention_at: "2026-11-30T10:01:00Z",
      status: "pending_human",
      ai_enabled: true,
    },
  ],
};

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    admin: { id: "a1", email: "admin@clinic.test", full_name: "Admin", role: "admin" },
    token: "token",
    login: async () => {},
    logout: () => {},
  }),
}));

vi.mock("../services/api", () => ({
  api: vi.fn((path: string) => {
    if (path === "/api/conversations/overview") return Promise.resolve(overview);
    if (path.startsWith("/api/conversations?")) {
      return Promise.resolve({
        items: [
          {
            id: "conv-1",
            patient_id: "p1",
            patient_name: "Meera Shah",
            patient_phone: "+919876543210",
            status: "pending_human",
            assigned_to: null,
            ai_enabled: false,
            attention_required: true,
            attention_reason: "emergency",
            last_message: "I can't breathe",
            last_patient_message: "I can't breathe",
            last_message_at: "2026-11-30T10:00:00Z",
            unread: true,
            messages: [],
          },
          {
            id: "conv-2",
            patient_id: "p2",
            patient_name: "",
            patient_phone: "+919811122233",
            status: "open",
            assigned_to: null,
            ai_enabled: true,
            attention_required: false,
            attention_reason: null,
            last_message: "Clinic hours are 10am to 7pm",
            last_patient_message: "What time are you open?",
            last_message_at: "2026-11-30T09:00:00Z",
            unread: false,
            messages: [],
          },
        ],
      });
    }
    return new Promise(() => {});
  }),
}));

import { ConversationsPage, DailyOverview, NeedsAttentionRows } from "./ConversationsPage";

function text(node: ReactElement) {
  return renderToStaticMarkup(node);
}

describe("Needs attention inbox", () => {
  it("shows the escalation reason, latest message, and flagged time", () => {
    const html = text(
      <MemoryRouter>
        <NeedsAttentionRows items={overview.attention_items} />
      </MemoryRouter>,
    );
    expect(html).toContain("Meera Shah");
    expect(html).toContain("Possible emergency");
    expect(html).toContain("I can&#x27;t breathe");
    expect(html).toContain("Flagged");
    expect(html).toContain("border-clay");
    expect(html).toContain("Needs attention");
  });

  it("renders inbox filters instead of only needs attention", () => {
    const html = text(
      <MemoryRouter>
        <ConversationsPage />
      </MemoryRouter>,
    );
    expect(html).toContain("Needs attention");
    expect(html).toContain("All");
    expect(html).toContain("Unread");
    expect(html).toContain("Search name or phone");
    expect(html).not.toContain("Human conversations");
  });
});

describe("daily overview", () => {
  it("renders stored today counts", () => {
    const html = text(
      <MemoryRouter>
        <DailyOverview overview={overview} loading={false} onOpen={() => {}} />
      </MemoryRouter>,
    );
    expect(html).toContain("Active today");
    expect(html).toContain("Incoming messages");
    expect(html).toContain("Awaiting staff reply");
    expect(html).toContain("Meera Shah");
  });
});
