import { describe, expect, it } from "vitest";
import type { TemplateItem } from "../types";
import {
  friendlyTemplateName,
  isCampaignTemplate,
  isLibraryMedia,
  isTemplateCompatible,
  templateCompatibility,
  templateVariableCount,
} from "./campaignTemplates";
import type { ContentItem } from "../types";

function template(partial: Partial<TemplateItem>): TemplateItem {
  return {
    id: "t1",
    name: "clinic_educational_update",
    language: "en",
    category: "MARKETING",
    status: "approved",
    meta_template_id: "meta-1",
    body_preview: "Hi {{1}}, {{2}}",
    header_type: "none",
    ...partial,
  };
}

describe("campaign template filtering", () => {
  it("keeps approved marketing templates and hides the rest", () => {
    expect(isCampaignTemplate(template({}))).toBe(true);
    expect(isCampaignTemplate(template({ name: "campaign", header_type: "image", body_preview: "Hi {{1}}, {{2}}" }))).toBe(true);
    expect(isCampaignTemplate(template({ status: "pending" }))).toBe(false);
    expect(isCampaignTemplate(template({ status: "rejected" }))).toBe(false);
    expect(isCampaignTemplate(template({ category: "UTILITY", name: "seasonal_utility_offer" }))).toBe(false);
    expect(isCampaignTemplate(template({ category: "AUTHENTICATION" }))).toBe(false);
    for (const name of [
      "appointment_booked",
      "appointment_confirmed",
      "appointment_rescheduled",
      "appointment_cancelled",
      "appointment_reminder",
      "appointment_reminder_1h",
      "appointment_feedback",
    ]) {
      expect(isCampaignTemplate(template({ category: "UTILITY", name }))).toBe(false);
      expect(isCampaignTemplate(template({ category: "MARKETING", name }))).toBe(false);
    }
  });

  it("never matches templates by a hardcoded sample name", () => {
    const sample = template({ name: "jaspers_market", category: "MARKETING", status: "approved", header_type: "image" });
    expect(isCampaignTemplate(sample)).toBe(true);
    expect(isTemplateCompatible(sample, "image")).toBe(true);
    expect(isTemplateCompatible(sample, "none")).toBe(false);
  });

  it("blocks selecting a template that does not support the chosen media", () => {
    const textOnly = template({ header_type: "none" });
    const image = template({ header_type: "image" });
    const video = template({ header_type: "video" });
    expect(templateCompatibility(textOnly, "none").compatible).toBe(true);
    expect(templateCompatibility(textOnly, "image").compatible).toBe(false);
    expect(templateCompatibility(image, "image").compatible).toBe(true);
    expect(templateCompatibility(image, "video").compatible).toBe(false);
    expect(templateCompatibility(video, "video").compatible).toBe(true);
    expect(templateCompatibility(video, "none").compatible).toBe(false);
    const document = template({ header_type: "document" });
    expect(templateCompatibility(document, "none").compatible).toBe(false);
    expect(templateCompatibility(document, "image").compatible).toBe(false);
    expect(templateCompatibility(document, "video").compatible).toBe(false);
  });

  it("counts body variables and titles templates for display", () => {
    expect(templateVariableCount("Hi {{1}}, {{2}}")).toBe(2);
    expect(templateVariableCount("Hello")).toBe(0);
    expect(friendlyTemplateName("clinic_educational_update")).toBe("Clinic educational update");
  });

  it("offers only jpg, png, and mp4 from the library", () => {
    const item = (mime: string): ContentItem => ({
      id: mime,
      title: mime,
      description: "",
      language: "en",
      category: "clinic_updates",
      media_type: "image",
      mime_type: mime,
      original_filename: null,
      preview_url: null,
      created_at: "2026-11-30T00:00:00Z",
    });
    expect(isLibraryMedia(item("image/jpeg"), "image")).toBe(true);
    expect(isLibraryMedia(item("image/png"), "image")).toBe(true);
    expect(isLibraryMedia(item("image/gif"), "image")).toBe(false);
    expect(isLibraryMedia(item("video/mp4"), "video")).toBe(true);
    expect(isLibraryMedia(item("video/webm"), "video")).toBe(false);
    expect(isLibraryMedia(item("application/pdf"), "image")).toBe(false);
  });
});
