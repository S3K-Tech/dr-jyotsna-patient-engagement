import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "../components/Layout";
import { api, mediaUrl } from "../services/api";
import { AUDIENCES, CATEGORIES, labelFor, type ContentItem, type TemplateItem } from "../types";

// Step order: Name → Template → Content → Audience → Preview → Send
const steps = ["Name", "Template", "Content", "Audience", "Preview", "Send"];

type ContentMode = "none" | "library" | "upload";

function acceptedMimes(headerType: string): string {
  if (headerType === "image") return "image/jpeg,image/png";
  if (headerType === "video") return "video/mp4";
  return "image/jpeg,image/png,video/mp4";
}

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const MAX_VIDEO_BYTES = 16 * 1024 * 1024;

function validateFile(file: File, headerType: string): string | null {
  const mime = file.type;
  const isImage = mime === "image/jpeg" || mime === "image/png";
  const isVideo = mime === "video/mp4";
  if (!isImage && !isVideo) return "Only JPG, PNG, or MP4 files are supported.";
  if (headerType === "image" && !isImage) return "This template only supports an image header (JPG or PNG).";
  if (headerType === "video" && !isVideo) return "This template only supports a video header (MP4).";
  if (isImage && file.size > MAX_IMAGE_BYTES) return "Image must be under 5 MB.";
  if (isVideo && file.size > MAX_VIDEO_BYTES) return "Video must be under 16 MB.";
  return null;
}

function headerTypeLabel(ht: string): string {
  if (ht === "image") return "image (JPG/PNG)";
  if (ht === "video") return "video (MP4)";
  if (ht === "document") return "image or video";
  return "";
}

function ContentThumbnail({ item }: { item: ContentItem }) {
  const url = mediaUrl(item.preview_url);
  if (!url) {
    return (
      <div className="flex h-20 w-20 flex-shrink-0 items-center justify-center rounded-lg bg-gray-100 text-2xl">
        📄
      </div>
    );
  }
  if (item.mime_type?.startsWith("video/")) {
    return (
      <video
        className="h-20 w-20 flex-shrink-0 rounded-lg bg-black object-cover"
        src={url}
        muted
        preload="metadata"
      />
    );
  }
  return <img className="h-20 w-20 flex-shrink-0 rounded-lg object-cover" src={url} alt={item.title} />;
}

function MediaBadge({ item }: { item: ContentItem }) {
  const label = item.mime_type?.startsWith("video/")
    ? "Video"
    : item.mime_type?.startsWith("image/")
    ? "Image"
    : item.media_type || "Text";
  const colour = item.mime_type?.startsWith("video/")
    ? "bg-purple-100 text-purple-700"
    : item.mime_type?.startsWith("image/")
    ? "bg-blue-100 text-blue-700"
    : "bg-gray-100 text-gray-600";
  return <span className={"inline-block rounded-full px-2 py-0.5 text-xs font-medium " + colour}>{label}</span>;
}

export function CampaignCreatePage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [contentId, setContentId] = useState("");
  const [contentMode, setContentMode] = useState<ContentMode>("none");
  const [audience, setAudience] = useState("all_opted_in");
  const [libraryItems, setLibraryItems] = useState<ContentItem[]>([]);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [eligible, setEligible] = useState<number | null>(null);
  const [whenAt, setWhenAt] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState("");
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<ContentItem[]>("/api/content")
      .then(setLibraryItems)
      .catch((err: Error) => setError(err.message));
    api<TemplateItem[]>("/api/templates")
      .then(setTemplates)
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    api<{ eligible_patients: number }>(`/api/campaigns/audience-preview?audience_type=${audience}`)
      .then((result) => setEligible(result.eligible_patients))
      .catch(() => setEligible(null));
  }, [audience]);

  const approved = templates.filter((item) => item.status === "approved");
  const selectedTemplate = templates.find((item) => item.id === templateId);
  const headerType = selectedTemplate?.header_type ?? "none";

  const compatibleLibrary = libraryItems.filter((item) => {
    if (headerType === "none") return false;
    if (headerType === "image") return item.mime_type?.startsWith("image/");
    if (headerType === "video") return item.mime_type?.startsWith("video/");
    if (headerType === "document")
      return item.mime_type?.startsWith("image/") || item.mime_type?.startsWith("video/");
    return false;
  });

  const selectedContent = libraryItems.find((item) => item.id === contentId);

  function onTemplateChange(id: string) {
    setTemplateId(id);
    setContentId("");
    setContentMode("none");
  }

  function onModeChange(mode: ContentMode) {
    setContentMode(mode);
    if (mode !== "library") setContentId("");
    setUploadError("");
    setUploadFile(null);
    setUploadTitle("");
  }

  async function handleUpload() {
    if (!uploadFile) { setUploadError("Choose a file to upload."); return; }
    const ve = validateFile(uploadFile, headerType);
    if (ve) { setUploadError(ve); return; }
    if (!uploadTitle.trim()) { setUploadError("Enter a title for this media."); return; }
    setUploading(true);
    setUploadError("");
    try {
      const body = new FormData();
      body.set("title", uploadTitle.trim());
      body.set("description", "");
      body.set("language", "en");
      body.set("category", "clinic_updates");
      body.set("media_type", uploadFile.type.startsWith("video/") ? "video" : "image");
      body.set("file", uploadFile);
      const newItem = await api<ContentItem>("/api/content", { method: "POST", body });
      const updated = await api<ContentItem[]>("/api/content");
      setLibraryItems(updated);
      setContentId(newItem.id);
      setContentMode("library");
      setUploadFile(null);
      setUploadTitle("");
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function submit(mode: "now" | "schedule") {
    setBusy(true);
    setError("");
    try {
      const campaign = await api<{ id: string }>("/api/campaigns", {
        method: "POST",
        body: JSON.stringify({
          name,
          content_id: contentId || null,
          whatsapp_template_id: templateId,
          audience_type: audience,
        }),
      });
      if (mode === "now") {
        await api(`/api/campaigns/${campaign.id}/send`, { method: "POST" });
      } else {
        await api(`/api/campaigns/${campaign.id}/schedule`, {
          method: "POST",
          body: JSON.stringify({ scheduled_at: new Date(whenAt).toISOString() }),
        });
      }
      navigate(`/campaigns/${campaign.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the campaign");
    } finally {
      setBusy(false);
    }
  }

  function continueDisabled(): boolean {
    if (step === 0) return !name.trim();
    if (step === 1) return !templateId;
    if (step === 2 && contentMode === "library") return !contentId;
    return false;
  }

  return (
    <div>
      <PageHeader title="New campaign" />
      <ol className="mb-6 flex flex-wrap gap-2 text-sm">
        {steps.map((label, index) => (
          <li
            key={label}
            className={"rounded-full px-3 py-1 " + (index === step ? "bg-tide text-white" : "bg-white")}
          >
            {index + 1}. {label}
          </li>
        ))}
      </ol>
      {error && <p className="mb-4 text-clay">{error}</p>}

      <section className="panel space-y-4 p-6">
        {step === 0 && (
          <label className="block">
            Campaign name
            <input className="mt-1" value={name} onChange={(event) => setName(event.target.value)} />
          </label>
        )}

        {step === 1 && (
          <div className="space-y-2">
            {approved.length === 0 && (
              <p className="text-sm">
                No approved templates yet. Sync them from Meta on the Templates page, or register one that Business
                Manager has already approved.
              </p>
            )}
            {approved.map((item) => (
              <label key={item.id} className="block rounded-xl border border-line p-3 text-sm">
                <span className="flex gap-2">
                  <input
                    className="w-auto"
                    type="radio"
                    checked={templateId === item.id}
                    onChange={() => onTemplateChange(item.id)}
                  />
                  <span>
                    <strong>{item.name}</strong> · {item.language} · {item.meta_template_id || "no Meta id"}
                    {item.header_type !== "none" && (
                      <span className="ml-2 inline-block rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">
                        {item.header_type} header
                      </span>
                    )}
                    <span className="mt-1 block text-ink/70">{item.body_preview}</span>
                  </span>
                </span>
              </label>
            ))}
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            {headerType === "none" && (
              <div className="rounded-xl border border-line bg-gray-50 p-4 text-sm text-ink/70">
                <span className="mr-1 text-base">ℹ️</span>
                <strong className="text-ink">No media supported by this template.</strong> The selected WhatsApp
                template (<em>{selectedTemplate?.name}</em>) is text-only. The campaign will be sent without any
                media attachment.
              </div>
            )}

            {headerType !== "none" && (
              <>
                <p className="text-sm text-ink/70">
                  The selected template supports a{" "}
                  <strong className="text-ink">{headerTypeLabel(headerType)}</strong> header.
                </p>
                <div className="space-y-2">
                  <label className="flex cursor-pointer items-center gap-2 text-sm">
                    <input className="w-auto" type="radio" checked={contentMode === "none"} onChange={() => onModeChange("none")} />
                    No media attachment
                  </label>
                  <label className="flex cursor-pointer items-center gap-2 text-sm">
                    <input className="w-auto" type="radio" checked={contentMode === "library"} onChange={() => onModeChange("library")} />
                    Choose from Content Library
                  </label>
                  <label className="flex cursor-pointer items-center gap-2 text-sm">
                    <input className="w-auto" type="radio" checked={contentMode === "upload"} onChange={() => onModeChange("upload")} />
                    Upload new media
                  </label>
                </div>

                {contentMode === "library" && (
                  <div className="mt-2 space-y-2">
                    {compatibleLibrary.length === 0 && (
                      <p className="rounded-lg border border-dashed border-line p-4 text-center text-sm text-ink/60">
                        No compatible {headerTypeLabel(headerType)} items in the Content Library yet.
                        <br />
                        Switch to &ldquo;Upload new media&rdquo; to add one.
                      </p>
                    )}
                    {compatibleLibrary.map((item) => {
                      const selected = contentId === item.id;
                      return (
                        <label
                          key={item.id}
                          className={"flex cursor-pointer items-center gap-3 rounded-xl border p-3 transition-colors " + (selected ? "border-tide bg-tide/5" : "border-line hover:border-tide/40 hover:bg-gray-50")}
                        >
                          <input className="w-auto" type="radio" checked={selected} onChange={() => setContentId(item.id)} />
                          <ContentThumbnail item={item} />
                          <div className="min-w-0 flex-1">
                            <p className="font-medium leading-tight">{item.title}</p>
                            <div className="mt-1 flex flex-wrap items-center gap-2">
                              <MediaBadge item={item} />
                              <span className="text-xs text-ink/50">{labelFor(CATEGORIES, item.category)}</span>
                              {item.original_filename && (
                                <span className="truncate text-xs text-ink/40" title={item.original_filename}>
                                  {item.original_filename}
                                </span>
                              )}
                            </div>
                          </div>
                          {selected && (
                            <button
                              type="button"
                              className="ml-auto flex-shrink-0 text-xs text-clay hover:underline"
                              onClick={(e) => { e.preventDefault(); setContentId(""); }}
                            >
                              Remove
                            </button>
                          )}
                        </label>
                      );
                    })}
                    {selectedContent && (
                      <div className="rounded-lg border border-tide/30 bg-tide/5 p-3 text-sm">
                        <p className="font-medium text-tide">✓ Selected: {selectedContent.title}</p>
                        <p className="mt-0.5 text-xs text-ink/60">{selectedContent.original_filename || selectedContent.media_type}</p>
                      </div>
                    )}
                  </div>
                )}

                {contentMode === "upload" && (
                  <div className="rounded-xl border border-line p-4 space-y-3">
                    <h3 className="font-medium text-sm">Upload new media</h3>
                    <label className="block text-sm">
                      Title <span className="text-clay">*</span>
                      <input className="mt-1" placeholder="e.g. Post-op care flyer" value={uploadTitle} onChange={(e) => setUploadTitle(e.target.value)} />
                    </label>
                    <label className="block text-sm">
                      File <span className="text-clay">*</span>
                      <input
                        ref={fileInputRef}
                        className="mt-1 block w-full text-sm"
                        type="file"
                        accept={acceptedMimes(headerType)}
                        onChange={(e) => {
                          const file = e.target.files?.[0] ?? null;
                          setUploadFile(file);
                          if (file) {
                            const err = validateFile(file, headerType);
                            setUploadError(err ?? "");
                          }
                        }}
                      />
                      <span className="text-xs text-ink/50">
                        {headerType === "image" ? "Accepted: JPG, PNG (max 5 MB)" : headerType === "video" ? "Accepted: MP4 (max 16 MB)" : "Accepted: JPG, PNG (max 5 MB) · MP4 (max 16 MB)"}
                      </span>
                    </label>
                    {uploadFile && (
                      <p className="text-xs text-ink/60">Selected: <strong>{uploadFile.name}</strong> ({(uploadFile.size / 1024).toFixed(0)} KB)</p>
                    )}
                    {uploadError && <p className="text-sm text-clay">{uploadError}</p>}
                    <button
                      className="primary"
                      type="button"
                      disabled={uploading || !uploadFile || !uploadTitle.trim()}
                      onClick={handleUpload}
                    >
                      {uploading ? "Uploading…" : "Upload & select"}
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {step === 3 && (
          <div className="space-y-2">
            {AUDIENCES.map(([value, label]) => (
              <label key={value} className="flex gap-2 text-sm">
                <input className="w-auto" type="radio" checked={audience === value} onChange={() => setAudience(value)} />
                {label}
              </label>
            ))}
            <p className="text-sm text-ink/70">Eligible opted-in patients: {eligible ?? "…"}</p>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-2 text-sm">
            <p><strong>Name.</strong> {name}</p>
            <p>
              <strong>Template.</strong>{" "}
              {selectedTemplate ? `${selectedTemplate.name} (${selectedTemplate.language})` : "None selected"}
            </p>
            <p>
              <strong>Media.</strong>{" "}
              {selectedContent
                ? `${selectedContent.title} — ${selectedContent.original_filename || selectedContent.media_type}`
                : headerType === "none"
                ? "No media (text-only template)"
                : "No attachment"}
            </p>
            <p><strong>Audience.</strong> {labelFor(AUDIENCES, audience)} · {eligible ?? 0} eligible</p>
            <p className="text-ink/70">
              Only patients with an active WhatsApp opt-in are included. Opted-out patients are left out even if
              they match the audience.
            </p>
            {headerType !== "none" && !contentId && (
              <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-800">
                ⚠️ This template supports a {headerTypeLabel(headerType)} header but no media was attached. Meta
                will reject the send unless the template allows an empty header.
              </p>
            )}
          </div>
        )}

        {step === 5 && (
          <div className="space-y-3">
            <button className="primary" disabled={busy} type="button" onClick={() => submit("now")}>Send now</button>
            <div className="flex flex-wrap items-center gap-2">
              <input className="max-w-xs" type="datetime-local" value={whenAt} onChange={(event) => setWhenAt(event.target.value)} />
              <button className="secondary" disabled={busy || !whenAt} type="button" onClick={() => submit("schedule")}>Schedule</button>
            </div>
          </div>
        )}

        <div className="flex gap-2">
          {step > 0 && (
            <button className="secondary" type="button" onClick={() => setStep((value) => value - 1)}>Back</button>
          )}
          {step < 5 && (
            <button
              className="primary"
              type="button"
              disabled={continueDisabled()}
              onClick={() => setStep((value) => value + 1)}
            >
              Continue
            </button>
          )}
        </div>
      </section>
    </div>
  );
}
