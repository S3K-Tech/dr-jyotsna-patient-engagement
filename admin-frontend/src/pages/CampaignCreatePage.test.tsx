import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    admin: { id: "a1", email: "admin@clinic.test", full_name: "Admin", role: "admin" },
    token: "token",
    login: async () => {},
    logout: () => {},
  }),
}));

vi.mock("../services/api", () => ({
  api: vi.fn(() => new Promise(() => {})),
  mediaUrl: (path: string | null) => path,
}));

const memory = new Map<string, string>();
vi.stubGlobal("sessionStorage", {
  getItem: (key: string) => memory.get(key) ?? null,
  setItem: (key: string, value: string) => memory.set(key, value),
  removeItem: (key: string) => memory.delete(key),
  clear: () => memory.clear(),
});

import { CampaignCreatePage, WhatsAppPreview } from "./CampaignCreatePage";
import type { ContentItem } from "../types";

function html(node: ReactElement) {
  return renderToStaticMarkup(node);
}

describe("campaign creation wizard", () => {
  it("starts with campaign name and the three campaign types", () => {
    const markup = html(
      <MemoryRouter>
        <CampaignCreatePage />
      </MemoryRouter>,
    );
    expect(markup).toContain("Campaign name");
    expect(markup).toContain("Educational post");
    expect(markup).toContain("Clinic update");
    expect(markup).toContain("Marketing message");
    expect(markup).toContain("Discard draft");
    expect(markup).not.toContain("appointment_reminder");
  });

  it("previews selected image or video and still allows text only", () => {
    const image = html(
      <WhatsAppPreview
        campaignName="Tips"
        bodyText="Hello there"
        selectedContent={media("image/jpeg", "/media/photo.jpg", "Clinic photo")}
        recipientCount={1}
      />,
    );
    expect(image).toContain("/media/photo.jpg");
    expect(image).toContain("<img");
    expect(image).toContain("Hello there");

    const video = html(
      <WhatsAppPreview
        campaignName="Tips"
        bodyText="Hello there"
        selectedContent={media("video/mp4", "/media/clip.mp4", "Clinic clip")}
        recipientCount={1}
      />,
    );
    expect(video).toContain("/media/clip.mp4");
    expect(video).toContain("<video");

    const textOnly = html(
      <WhatsAppPreview campaignName="Tips" bodyText="Hello there" selectedContent={null} recipientCount={1} />,
    );
    expect(textOnly).toContain("Hello there");
    expect(textOnly).not.toContain("<img");
    expect(textOnly).not.toContain("<video");
  });
});

function media(mime: string, url: string, title: string): ContentItem {
  return {
    id: title,
    title,
    description: "",
    language: "en",
    category: "clinic_updates",
    media_type: mime.startsWith("video/") ? "video" : "image",
    mime_type: mime,
    original_filename: title,
    preview_url: url,
    created_at: "2026-11-30T00:00:00Z",
  };
}
