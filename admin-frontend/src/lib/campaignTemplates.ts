import type { ContentItem, TemplateItem } from "../types";

export type MediaKind = "none" | "image" | "video";
export type MediaSource = "library" | "upload";

const TEMPLATE_VARIABLE = /\{\{\s*(\d+)\s*\}\}/g;

/** {{1}} is the patient's first name and {{2}} is the campaign message. */
export function templateVariableCount(body: string): number {
  const indexes = Array.from(body.matchAll(TEMPLATE_VARIABLE), (match) => Number(match[1]));
  return indexes.length ? Math.max(...indexes) : 0;
}

export function friendlyTemplateName(name: string): string {
  const spaced = name.replace(/_/g, " ").trim();
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function friendlyHeaderLabel(headerType: string): string {
  if (headerType === "image") return "Image";
  if (headerType === "video") return "Video";
  if (headerType === "document") return "Document";
  return "Text only";
}

export function mediaKindFromContent(item: ContentItem | null): MediaKind {
  if (!item) return "none";
  if (isLibraryMedia(item, "video")) return "video";
  if (isLibraryMedia(item, "image")) return "image";
  return "none";
}

export function isLibraryMedia(item: ContentItem, kind: MediaKind): boolean {
  const mime = (item.mime_type || "").toLowerCase();
  if (kind === "image") return mime === "image/jpeg" || mime === "image/png";
  if (kind === "video") return mime === "video/mp4";
  return false;
}

export function templateCompatibility(
  template: TemplateItem,
  mediaKind: MediaKind,
): { compatible: boolean; reason: string } {
  const header = template.header_type || "none";
  if (header === "document") {
    return {
      compatible: false,
      reason: "Needs a document file. Campaigns can attach a JPG, PNG, or MP4, which this format cannot use.",
    };
  }
  if (mediaKind === "none") {
    if (header === "none") return { compatible: true, reason: "Supports a text-only message." };
    return {
      compatible: false,
      reason: `Needs ${friendlyHeaderLabel(header).toLowerCase()}. Attach matching media to use this format.`,
    };
  }
  if (mediaKind === "image") {
    if (header === "image") {
      return { compatible: true, reason: "Supports the selected JPG or PNG image." };
    }
    if (header === "none") {
      return { compatible: false, reason: "Text only — does not include the selected image." };
    }
    return { compatible: false, reason: "Needs a video, not an image." };
  }
  if (header === "video") {
    return { compatible: true, reason: "Supports the selected MP4 video." };
  }
  if (header === "none") {
    return { compatible: false, reason: "Text only — does not include the selected video." };
  }
  return { compatible: false, reason: "Needs an image, not a video." };
}

export function isTemplateCompatible(template: TemplateItem, mediaKind: MediaKind): boolean {
  return templateCompatibility(template, mediaKind).compatible;
}

const AUTOMATED_WORKFLOW_TEMPLATE =
  /^appointment_(booked|confirmed|rescheduled|cancelled|reminder|feedback)($|_)/;

/** Appointment, reminder, and feedback templates belong to automated workflows. */
export function isAutomatedWorkflowTemplate(name: string): boolean {
  const normalized = name.trim().toLowerCase().replace(/[\s-]+/g, "_");
  return AUTOMATED_WORKFLOW_TEMPLATE.test(normalized);
}

/** Client-side backup for campaign listing. The API already filters with purpose=campaign. */
export function isCampaignTemplate(template: TemplateItem): boolean {
  if ((template.status || "").trim().toLowerCase() !== "approved") return false;
  if ((template.category || "").trim().toUpperCase() !== "MARKETING") return false;
  if (isAutomatedWorkflowTemplate(template.name)) return false;
  return true;
}

export function renderTemplatePreview(body: string, name: string, message: string): string {
  const values = [name, message];
  return body.replace(TEMPLATE_VARIABLE, (raw, index: string) => values[Number(index) - 1] || raw);
}
