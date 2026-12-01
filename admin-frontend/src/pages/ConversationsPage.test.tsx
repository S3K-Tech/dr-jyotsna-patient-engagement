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
    return new Promise(() => {});
  }),
}));

import { ConversationsPage, NeedsAttentionRows } from "./ConversationsPage";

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

  it("renders the conversations tabs", () => {
    const html = text(
      <MemoryRouter>
        <ConversationsPage />
      </MemoryRouter>,
    );
    expect(html).toContain("Needs attention");
    expect(html).toContain("Human conversations");
  });
});

