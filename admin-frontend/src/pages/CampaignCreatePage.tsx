import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { PageHeader } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import {
  AUDIENCE_PAGE_SIZE,
  deselectAll,
  EMPTY_FILTERS,
  isSelected,
  selectAllMatching,
  selectionFromDraft,
  selectionPayload,
  togglePatient,
  type AudienceFilters,
  type RecipientSelection,
} from "../lib/audienceSelection";
import { clearDraft, EMPTY_DRAFT, loadDraft, persistDraftResult, saveDraft, type CampaignDraft } from "../lib/campaignState";
import {
  friendlyHeaderLabel,
  friendlyTemplateName,
  isCampaignTemplate,
  isLibraryMedia,
  mediaKindFromContent,
  renderTemplatePreview,
  templateCompatibility,
  templateVariableCount,
  type MediaKind,
} from "../lib/campaignTemplates";
import { api, mediaUrl } from "../services/api";
import { AUDIENCES, type AudiencePreview, type ContentItem, type TemplateItem } from "../types";

// ─── Constants ────────────────────────────────────────────────────────────────

const STEPS = [
  { id: "campaign", label: "Campaign" },
  { id: "content", label: "Content" },
  { id: "message", label: "WhatsApp Message" },
  { id: "patients", label: "Recipients" },
  { id: "preview", label: "Preview" },
  { id: "send", label: "Send" },
];

// Broadcasts only. Appointment reminders go to one patient from their appointment, not through campaigns.
const CAMPAIGN_TYPES: { value: string; label: string; desc: string; icon: string; example: string }[] = [
  {
    value: "educational",
    label: "Educational post",
    desc: "Share health tips, care guides, or post-op instructions",
    icon: "📚",
    example: "5 things to know before rhinoplasty",
  },
  {
    value: "clinic_update",
    label: "Clinic update",
    desc: "New services, holiday hours, or announcements",
    icon: "🏥",
    example: "The clinic will be closed on 20 October for Diwali.",
  },
  {
    value: "marketing",
    label: "Marketing message",
    desc: "Promotions, events, or awareness campaigns",
    icon: "📣",
    example: "Free ENT check-up camp this Saturday, 10 am to 1 pm.",
  },
];

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const MAX_VIDEO_BYTES = 16 * 1024 * 1024;
const MAX_MESSAGE_CHARS = 600;

// ─── Helpers ──────────────────────────────────────────────────────────────────

/** WhatsApp template values cannot contain line breaks, so they are sent as a single line. */
function oneLine(text: string): string {
  return text.split(/\s+/).filter(Boolean).join(" ");
}

function firstName(name: string | undefined): string {
  return name?.trim().split(/\s+/)[0] || "there";
}

function renderTemplate(body: string, name: string, message: string): string {
  return renderTemplatePreview(body, name, oneLine(message));
}

function validateFile(file: File): string | null {
  const mime = file.type;
  const isImage = mime === "image/jpeg" || mime === "image/png";
  const isVideo = mime === "video/mp4";
  if (!isImage && !isVideo) return "Only JPG, PNG, or MP4 files are supported.";
  if (isImage && file.size > MAX_IMAGE_BYTES) return "Image must be under 5 MB.";
  if (isVideo && file.size > MAX_VIDEO_BYTES) return "Video must be under 16 MB.";
  return null;
}

function AudienceBreakdown({ preview }: { preview: AudiencePreview | null }) {
  if (!preview) return <p className="text-sm text-stone-500">Audience preview is still loading.</p>;
  const rows: Array<[string, number]> = [
    ["Matching filters", preview.matching],
    ["Eligible recipients", preview.eligible],
    ["Opted out", preview.opted_out],
    ["No WhatsApp opt-in", preview.no_opt_in],
    ["Inactive", preview.inactive],
    ["Not the WhatsApp contact", preview.not_primary],
    ["Invalid or missing phone", preview.invalid_phone],
    ["Duplicate phone", preview.duplicate_phone],
  ];
  const cost = preview.cost;
  return (
    <div className="rounded-xl border border-stone-200 p-4 text-sm">
      <p className="font-medium text-stone-800">Audience</p>
      <p className="mt-1 text-xs text-stone-500">
        Eligible recipients are the people this campaign will send to. Exclusion counts cover everyone matching the search, interest, dates, and appointment filters.
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-2">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-stone-400">{label}</dt>
            <dd className="font-medium text-stone-800">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-xs text-stone-500">
        {cost.available && cost.total && cost.currency
          ? `Estimated cost ${cost.currency} ${cost.total} (${cost.currency} ${cost.unit_price} each). This is not a bill.`
          : cost.reason || "Cost estimate is unavailable."}
      </p>
    </div>
  );
}

// ─── Sub-components ────────────────────────────────────────────────────────────

function StepIndicator({ step }: { step: number }) {
  return (
    <div className="mb-8">
      <div className="flex items-center gap-0">
        {STEPS.map((s, i) => (
          <div key={s.id} className="flex items-center flex-1 last:flex-none">
            <div className="flex flex-col items-center">
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition-all duration-300 ${
                  i < step
                    ? "bg-[#0f6e68] text-white"
                    : i === step
                    ? "bg-[#0f6e68] text-white ring-4 ring-[#0f6e68]/20"
                    : "bg-stone-200 text-stone-500"
                }`}
              >
                {i < step ? "✓" : i + 1}
              </div>
              <span
                className={`mt-1 text-xs font-medium whitespace-nowrap ${
                  i === step ? "text-[#0f6e68]" : i < step ? "text-stone-600" : "text-stone-400"
                }`}
              >
                {s.label}
              </span>
            </div>
            {i < STEPS.length - 1 && (
              <div
                className={`flex-1 h-0.5 mx-1 mb-4 transition-colors duration-300 ${
                  i < step ? "bg-[#0f6e68]" : "bg-stone-200"
                }`}
              />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}



export function WhatsAppPreview({
  campaignName,
  bodyText,
  selectedContent,
  recipientCount,
}: {
  campaignName: string;
  bodyText: string;
  selectedContent: ContentItem | null;
  recipientCount: number;
}) {
  const mediaPreviewUrl = selectedContent ? mediaUrl(selectedContent.preview_url) : null;
  const isVideo = selectedContent?.mime_type?.startsWith("video/");

  return (
    <div className="mx-auto max-w-xs">
      {/* Phone frame */}
      <div className="rounded-3xl border-4 border-stone-800 bg-stone-800 shadow-2xl overflow-hidden">
        {/* Status bar */}
        <div className="bg-stone-800 px-4 pt-3 pb-1 flex justify-between items-center">
          <span className="text-white text-xs font-medium">9:41</span>
          <span className="text-white text-xs">●●●</span>
        </div>
        {/* WhatsApp header */}
        <div className="bg-[#128C7E] px-3 py-2 flex items-center gap-2">
          <div className="w-8 h-8 rounded-full bg-white/30 flex items-center justify-center text-white text-sm font-bold">
            🏥
          </div>
          <div>
            <p className="text-white text-xs font-semibold leading-tight">Dr. Jyotsna Jagtap</p>
            <p className="text-white/80 text-[10px]">ENT Hospital</p>
          </div>
        </div>
        {/* Chat area */}
        <div className="bg-[#ECE5DD] min-h-48 p-3 flex flex-col gap-2">
          {/* Timestamp */}
          <div className="text-center">
            <span className="bg-white/60 text-stone-500 text-[9px] px-2 py-0.5 rounded-full">Today</span>
          </div>
          {/* Message bubble */}
          <div className="bg-white rounded-xl rounded-tl-none p-2.5 shadow-sm max-w-[90%] self-start">
            {/* Media preview */}
            {mediaPreviewUrl && (
              <div className="rounded-lg overflow-hidden mb-2 bg-stone-200">
                {isVideo ? (
                  <video src={mediaPreviewUrl} className="w-full h-32 object-cover" muted preload="metadata" />
                ) : (
                  <img src={mediaPreviewUrl} alt="Campaign media" className="w-full h-32 object-cover" />
                )}
              </div>
            )}
            {!mediaPreviewUrl && selectedContent && (
              <div className="rounded-lg bg-stone-100 mb-2 h-20 flex items-center justify-center text-2xl">
                {isVideo ? "🎬" : "🖼️"}
              </div>
            )}
            {/* Body text */}
            <p className="text-stone-800 text-xs leading-relaxed whitespace-pre-wrap">{bodyText}</p>
            {/* Footer */}
            <div className="mt-1.5 flex items-center justify-between">
              <span className="text-[#128C7E] text-[9px] font-medium">{campaignName || "Campaign"}</span>
              <span className="text-stone-400 text-[9px]">✓✓</span>
            </div>
          </div>
        </div>
      </div>
      {/* Recipient count below phone */}
      <div className="mt-4 text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-sm font-medium text-emerald-700">
          <span>👥</span> {recipientCount} recipient{recipientCount !== 1 ? "s" : ""}
        </span>
      </div>
    </div>
  );
}

// ─── Main Component ────────────────────────────────────────────────────────────

export function CampaignCreatePage() {
  const { admin } = useAuth();
  const canSend = can(admin, "campaigns.send");
  const navigate = useNavigate();
  const [restored] = useState<CampaignDraft | null>(() => loadDraft(sessionStorage));
  const initial = restored ?? EMPTY_DRAFT;
  const [showRestored, setShowRestored] = useState(restored !== null);
  const [step, setStep] = useState(initial.step);

  // Step 1 — Campaign
  const [campaignName, setCampaignName] = useState(initial.campaignName);
  const [campaignType, setCampaignType] = useState(initial.campaignType);

  // Step 2 — Content
  const [messageText, setMessageText] = useState(initial.messageText);
  const [contentMode, setContentMode] = useState<"none" | "library" | "upload">(initial.contentMode);
  const [mediaKind, setMediaKind] = useState<MediaKind>(initial.mediaKind);
  const [selectedContentId, setSelectedContentId] = useState(initial.selectedContentId);
  const [libraryItems, setLibraryItems] = useState<ContentItem[]>([]);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadPreviewUrl, setUploadPreviewUrl] = useState<string | null>(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [uploading, setUploading] = useState(false);
  const uploadLock = useRef(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // Step 3 — WhatsApp Template
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState(initial.selectedTemplateId);

  // Step 4 — Patients. Select-all is resolved on the server; this page only keeps the current rows.
  const [filters, setFilters] = useState<AudienceFilters>({
    ...initial.audienceFilters,
    search: initial.audienceFilters.search || initial.patientSearch,
  });
  const [selection, setSelection] = useState<RecipientSelection>(() => selectionFromDraft(initial));
  const [patientPage, setPatientPage] = useState(0);
  const [preview, setPreview] = useState<AudiencePreview | null>(null);
  const [loadingPatients, setLoadingPatients] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [libraryReady, setLibraryReady] = useState(false);
  const [templatesReady, setTemplatesReady] = useState(false);

  // Step 6 — Send
  const [whenAt, setWhenAt] = useState(initial.whenAt);
  const [busyMode, setBusyMode] = useState<null | "now" | "schedule">(null);
  const [error, setError] = useState("");
  const submitLock = useRef(false);
  const created = useRef({ id: initial.createdCampaignId, signature: initial.createdSignature });
  const finished = useRef(false);
  const busy = busyMode !== null;

  function currentDraft(): CampaignDraft {
    return {
      step,
      campaignName,
      campaignType,
      messageText,
      contentMode,
      mediaKind,
      selectedContentId,
      selectedTemplateId,
      selectedPatientIds: selection.mode === "manual" ? selection.ids : [],
      patientSearch: filters.search,
      selectionMode: selection.mode,
      excludedPatientIds: selection.mode === "matching" ? selection.excludedIds : [],
      audienceFilters: filters,
      whenAt,
      createdCampaignId: created.current.id,
      createdSignature: created.current.signature,
    };
  }

  useEffect(() => {
    if (!finished.current) saveDraft(sessionStorage, currentDraft());
  }, [step, campaignName, campaignType, messageText, contentMode, mediaKind, selectedContentId, selectedTemplateId, selection, filters, whenAt]);

  function discardDraft() {
    clearDraft(sessionStorage);
    created.current = { id: "", signature: "" };
    setStep(EMPTY_DRAFT.step);
    setCampaignName(EMPTY_DRAFT.campaignName);
    setCampaignType(EMPTY_DRAFT.campaignType);
    setMessageText(EMPTY_DRAFT.messageText);
    setContentMode(EMPTY_DRAFT.contentMode);
    setMediaKind(EMPTY_DRAFT.mediaKind);
    setSelectedContentId(EMPTY_DRAFT.selectedContentId);
    setSelectedTemplateId(EMPTY_DRAFT.selectedTemplateId);
    setSelection(deselectAll());
    setFilters(EMPTY_FILTERS);
    setPatientPage(0);
    setPreview(null);
    setWhenAt(EMPTY_DRAFT.whenAt);
    setUploadFile(null);
    setUploadTitle("");
    setError("");
    setShowRestored(false);
  }

  // ── Data loading ──────────────────────────────────────────────────────────

  useEffect(() => {
    api<ContentItem[]>("/api/content")
      .then(setLibraryItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLibraryReady(true));
    api<TemplateItem[]>("/api/templates?purpose=campaign")
      .then((rows) => setTemplates(rows.filter(isCampaignTemplate)))
      .catch((err: Error) => setError(err.message))
      .finally(() => setTemplatesReady(true));
  }, []);

  useEffect(() => {
    if (!uploadFile) {
      setUploadPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(uploadFile);
    setUploadPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [uploadFile]);

  useEffect(() => {
    if (step < 3) return;
    let cancelled = false;
    setLoadingPatients(true);
    setPreviewError("");
    const handle = window.setTimeout(() => {
      api<AudiencePreview>("/api/campaigns/audience-preview", {
        method: "POST",
        body: JSON.stringify({
          ...selectionPayload(selection, filters),
          limit: AUDIENCE_PAGE_SIZE,
          offset: patientPage * AUDIENCE_PAGE_SIZE,
        }),
      })
        .then((res) => {
          if (!cancelled) setPreview(res);
        })
        .catch((err: Error) => {
          if (!cancelled) setPreviewError(err.message);
        })
        .finally(() => {
          if (!cancelled) setLoadingPatients(false);
        });
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [step, filters, selection, patientPage]);

  // ── Derived state ─────────────────────────────────────────────────────────

  const selectedContent = libraryItems.find((item) => item.id === selectedContentId) ?? null;
  const attachedMediaType: MediaKind =
    selectedContent ? mediaKindFromContent(selectedContent) : mediaKind === "none" ? "none" : mediaKind;

  const campaignTemplates = templates.filter(isCampaignTemplate);
  const selectedTemplate = campaignTemplates.find((t) => t.id === selectedTemplateId) ?? null;
  const selectedFitsMedia = selectedTemplate ? templateCompatibility(selectedTemplate, attachedMediaType).compatible : false;
  const selectedType = CAMPAIGN_TYPES.find((ct) => ct.value === campaignType) ?? null;
  const templateNeedsMessage = selectedTemplate ? templateVariableCount(selectedTemplate.body_preview) >= 2 : false;
  const messageMissing = templateNeedsMessage && oneLine(messageText) === "";
  const messageUnused = selectedTemplate !== null && !templateNeedsMessage && oneLine(messageText) !== "";

  useEffect(() => {
    if (selectedTemplateId && selectedTemplate && !selectedFitsMedia) {
      setSelectedTemplateId("");
    }
  }, [attachedMediaType, selectedTemplateId, selectedTemplate, selectedFitsMedia]);

  const patients = preview?.items ?? [];
  const selectedCount = preview?.eligible ?? 0;
  const previewPatient = patients.find((patient) => patient.eligible && isSelected(selection, patient.id)) ?? patients.find((patient) => patient.eligible);
  const patientPages = Math.max(1, Math.ceil((preview?.total ?? 0) / AUDIENCE_PAGE_SIZE));
  const previewBody = selectedTemplate
    ? renderTemplate(selectedTemplate.body_preview, firstName(previewPatient?.name), messageText)
    : "(Choose a WhatsApp message format to see the preview)";

  // ── Actions ───────────────────────────────────────────────────────────────

  function updateFilters(patch: Partial<AudienceFilters>) {
    setFilters((current) => ({ ...current, ...patch }));
    setPatientPage(0);
  }

  async function handleUpload() {
    if (uploadLock.current) return;
    if (!uploadFile) {
      setUploadError("Please choose a file.");
      return;
    }
    const ve = validateFile(uploadFile);
    if (ve) {
      setUploadError(ve);
      return;
    }
    if (!uploadTitle.trim()) {
      setUploadError("Please enter a name for this media.");
      return;
    }
    uploadLock.current = true;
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
      setSelectedContentId(newItem.id);
      setMediaKind(uploadFile.type.startsWith("video/") ? "video" : "image");
      setContentMode("library");
      setUploadFile(null);
      setUploadTitle("");
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed. Please try again.");
    } finally {
      uploadLock.current = false;
      setUploading(false);
    }
  }

  async function submit(mode: "now" | "schedule") {
    if (!canSend) {
      setError("Sending campaigns has not been turned on for your account.");
      return;
    }
    if (submitLock.current) return;
    submitLock.current = true;
    setBusyMode(mode);
    setError("");
    try {
      const payload = JSON.stringify({
        name: campaignName.trim(),
        campaign_type: campaignType,
        message_text: templateNeedsMessage ? messageText.trim() : null,
        content_id: selectedContentId || null,
        whatsapp_template_id: selectedTemplateId,
        audience_type: filters.segment || "all_opted_in",
        audience: selectionPayload(selection, filters),
      });
      let campaignId = created.current.signature === payload ? created.current.id : "";
      if (!campaignId) {
        const campaign = await api<{ id: string }>("/api/campaigns", { method: "POST", body: payload });
        campaignId = campaign.id;
        created.current = { id: campaignId, signature: payload };
        saveDraft(sessionStorage, currentDraft());
      }
      if (mode === "now") {
        await api(`/api/campaigns/${campaignId}/send`, { method: "POST" });
      } else {
        await api(`/api/campaigns/${campaignId}/schedule`, {
          method: "POST",
          body: JSON.stringify({ scheduled_at: new Date(whenAt).toISOString() }),
        });
      }
      finished.current = true;
      persistDraftResult(sessionStorage, currentDraft(), "success");
      navigate(`/campaigns/${campaignId}`);
    } catch (err) {
      if (!finished.current) persistDraftResult(sessionStorage, currentDraft(), "failure");
      setError(err instanceof Error ? err.message : "Could not save the campaign");
    } finally {
      submitLock.current = false;
      setBusyMode(null);
    }
  }

  // ── Navigation ────────────────────────────────────────────────────────────

  function chooseMediaKind(kind: MediaKind) {
    setMediaKind(kind);
    setUploadError("");
    if (kind === "none") {
      setContentMode("none");
      setSelectedContentId("");
      setUploadFile(null);
      return;
    }
    if (contentMode === "none") setContentMode("library");
    if (selectedContent && mediaKindFromContent(selectedContent) !== kind) {
      setSelectedContentId("");
    }
  }

  function canContinue(): boolean {
    if (step === 0) return campaignName.trim().length > 0 && campaignType !== "";
    if (step === 1) {
      if (mediaKind === "none") return true;
      return Boolean(selectedContentId);
    }
    if (step === 2) return selectedTemplateId !== "" && selectedFitsMedia && !messageMissing;
    if (step === 3) return selectedCount > 0 && !previewError;
    if (step === 4) return true;
    return true;
  }

  function continueLabel(): string {
    if (step === 4) return "Looks good, proceed";
    if (step === 5) return "";
    return "Continue →";
  }

  function continueHint(): string {
    if (canContinue()) return "";
    if (step === 0) {
      if (!campaignName.trim() && !campaignType) return "Add a campaign name and choose a message type.";
      if (!campaignName.trim()) return "Add a campaign name to continue.";
      return "Choose what kind of message this is.";
    }
    if (step === 1) {
      if (mediaKind === "image") return "Select or upload an image to continue.";
      if (mediaKind === "video") return "Select or upload a video to continue.";
    }
    if (step === 2) {
      if (!templatesReady) return "Message formats are still loading.";
      if (!selectedTemplateId) return "Choose a WhatsApp message format to continue.";
      if (!selectedFitsMedia) return "That format does not match the media you selected.";
      if (messageMissing) return "This format needs the message you write.";
    }
    if (step === 3) {
      if (loadingPatients && !preview) return "The patient list is still loading.";
      if (previewError) return previewError;
      return "Select at least one patient to continue.";
    }
    return "";
  }

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div className="max-w-3xl">
      <PageHeader
        title="New campaign"
        action={
          <button className="secondary" type="button" disabled={busy} onClick={discardDraft}>
            Discard draft
          </button>
        }
      />

      {showRestored && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-sm text-stone-700" role="status">
          <span>
            Your unsent draft was restored. Nothing has been sent.
            {initial.contentMode === "upload" && " Choose the upload file again: files are not kept between pages."}
          </span>
          <button type="button" className="text-xs underline" onClick={() => setShowRestored(false)}>Dismiss</button>
        </div>
      )}

      <StepIndicator step={step} />

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="panel p-7">
        {/* ── STEP 1: Campaign ── */}
        {step === 0 && (
          <div className="space-y-6">
            <div>
              <h2 className="font-display text-2xl text-stone-800 mb-1">Name your campaign</h2>
              <p className="text-sm text-stone-500">Give this campaign a clear name so you can find it later.</p>
            </div>
            <label className="block">
              <span className="text-sm font-medium text-stone-700">Campaign name</span>
              <input
                className="mt-1.5"
                placeholder="e.g. Post-op care tips – October"
                value={campaignName}
                onChange={(e) => setCampaignName(e.target.value)}
                autoFocus
              />
            </label>
            <div>
              <p className="text-sm font-medium text-stone-700 mb-3">What kind of message is this?</p>
              <div className="grid gap-3 sm:grid-cols-3">
                {CAMPAIGN_TYPES.map((ct) => (
                  <button
                    key={ct.value}
                    type="button"
                    onClick={() => setCampaignType(ct.value)}
                    aria-pressed={campaignType === ct.value}
                    className={`flex items-start gap-3 rounded-xl border-2 p-4 text-left transition-all duration-150 ${
                      campaignType === ct.value
                        ? "border-[#0f6e68] bg-[#0f6e68]/5 shadow-sm"
                        : "border-stone-200 bg-white hover:border-[#0f6e68]/40 hover:bg-stone-50"
                    }`}
                  >
                    <span className="text-2xl leading-none mt-0.5">{ct.icon}</span>
                    <div>
                      <p className={`font-semibold text-sm ${campaignType === ct.value ? "text-[#0f6e68]" : "text-stone-800"}`}>
                        {ct.label}
                      </p>
                      <p className="text-xs text-stone-500 mt-0.5 leading-snug">{ct.desc}</p>
                    </div>
                    {campaignType === ct.value && (
                      <span className="ml-auto text-[#0f6e68] text-lg flex-shrink-0">✓</span>
                    )}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* ── STEP 2: Content ── */}
        {step === 1 && (
          <div className="space-y-6">
            <div>
              <h2 className="font-display text-2xl text-stone-800 mb-1">Write your message</h2>
              <p className="text-sm text-stone-500">
                Write the topic or message for this {selectedType?.label.toLowerCase() ?? "campaign"}. Media is optional:
                leave it off for a text-only campaign, or attach a JPG, PNG, or MP4 from the media library. Each patient's
                first name is added automatically.
              </p>
            </div>

            {/* Message text */}
            <label className="block">
              <span className="text-sm font-medium text-stone-700">Your message</span>
              <textarea
                className="mt-1.5 min-h-[120px]"
                placeholder={`e.g. ${selectedType?.example ?? "5 things to know before rhinoplasty"}`}
                value={messageText}
                maxLength={MAX_MESSAGE_CHARS}
                onChange={(e) => setMessageText(e.target.value)}
                rows={4}
              />
              <span className="text-xs text-stone-400">
                {messageText.length}/{MAX_MESSAGE_CHARS} characters · WhatsApp shows this as one paragraph, so line breaks become spaces.
              </span>
            </label>

            {/* Media section */}
            <div>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium text-stone-700">Media</p>
                <Link className="text-xs text-[#0f6e68] underline" to="/content">
                  Open media library
                </Link>
              </div>
              <div className="flex gap-2 flex-wrap mb-5">
                {([
                  { id: "none", label: "No media" },
                  { id: "image", label: "Image" },
                  { id: "video", label: "Video" },
                ] as const).map((option) => (
                  <button
                    key={option.id}
                    type="button"
                    onClick={() => chooseMediaKind(option.id)}
                    aria-pressed={mediaKind === option.id}
                    className={`rounded-full px-4 py-2 text-sm font-medium border transition-all ${
                      mediaKind === option.id
                        ? "bg-[#0f6e68] text-white border-[#0f6e68] shadow-sm"
                        : "bg-white text-stone-600 border-stone-200 hover:border-[#0f6e68]/50 hover:bg-stone-50"
                    }`}
                  >
                    {option.label}
                  </button>
                ))}
              </div>

              {mediaKind !== "none" && (
                <div className="flex gap-2 flex-wrap mb-5">
                  {(["library", "upload"] as const).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => {
                        setContentMode(mode);
                        if (mode !== "library") setSelectedContentId("");
                        setUploadError("");
                      }}
                      aria-pressed={contentMode === mode}
                      className={`rounded-full px-4 py-2 text-sm font-medium border transition-all ${
                        contentMode === mode
                          ? "bg-[#0f6e68] text-white border-[#0f6e68] shadow-sm"
                          : "bg-white text-stone-600 border-stone-200 hover:border-[#0f6e68]/50 hover:bg-stone-50"
                      }`}
                    >
                      {mode === "library" ? "Choose from library" : "Upload new"}
                    </button>
                  ))}
                </div>
              )}

              {/* ── Library picker ── */}
              {mediaKind !== "none" && contentMode === "library" && (
                <div className="space-y-3">
                  {!libraryReady ? (
                    <div className="space-y-2 py-2" role="status">
                      <p className="text-sm text-stone-500">Loading media…</p>
                      <div className="h-24 animate-pulse rounded-xl bg-stone-100" />
                      <div className="h-24 animate-pulse rounded-xl bg-stone-100" />
                    </div>
                  ) : libraryItems.filter((item) => isLibraryMedia(item, mediaKind)).length === 0 ? (
                    <div className="rounded-xl border-2 border-dashed border-stone-200 p-8 text-center">
                      <div className="text-3xl mb-2">📂</div>
                      <p className="text-sm font-medium text-stone-500">No {mediaKind}s in your library yet.</p>
                      <p className="text-xs text-stone-400 mt-1">Switch to “Upload new” to add one, or open the media library.</p>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-96 overflow-y-auto pr-1">
                      {libraryItems
                        .filter((item) => isLibraryMedia(item, mediaKind))
                        .map((item) => {
                          const selected = selectedContentId === item.id;
                          return (
                            <label
                              key={item.id}
                              className={`relative flex flex-col cursor-pointer rounded-xl border-2 overflow-hidden transition-all duration-150 ${
                                selected
                                  ? "border-[#0f6e68] shadow-md ring-2 ring-[#0f6e68]/20"
                                  : "border-stone-200 hover:border-[#0f6e68]/50 hover:shadow-sm"
                              }`}
                            >
                              {/* Hidden radio – entire card is the label */}
                              <input
                                type="radio"
                                className="sr-only"
                                checked={selected}
                                onChange={() => setSelectedContentId(item.id)}
                              />
                              {/* Thumbnail – full-bleed inside card */}
                              <div className="h-32 w-full bg-stone-100 overflow-hidden flex items-center justify-center">
                                {(() => {
                                  const url = mediaUrl(item.preview_url);
                                  if (!url) return <span className="text-3xl">📄</span>;
                                  if (item.mime_type?.startsWith("video/"))
                                    return <video className="h-full w-full object-cover" src={url} muted preload="metadata" />;
                                  return <img className="h-full w-full object-cover" src={url} alt={item.title} />;
                                })()}
                              </div>
                              {/* Info row */}
                              <div className="flex items-center gap-2 px-3 py-2.5 bg-white">
                                <span className="text-sm flex-shrink-0">
                                  {item.mime_type?.startsWith("video/") ? "🎬" : "🖼️"}
                                </span>
                                <p className="text-sm font-medium text-stone-800 truncate flex-1 min-w-0">
                                  {item.title}
                                </p>
                                {selected && (
                                  <span className="flex-shrink-0 w-5 h-5 rounded-full bg-[#0f6e68] flex items-center justify-center text-white text-xs font-bold">
                                    ✓
                                  </span>
                                )}
                              </div>
                            </label>
                          );
                        })}
                    </div>
                  )}

                  {selectedContent && isLibraryMedia(selectedContent, mediaKind) && (
                    <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 space-y-2">
                      <p className="text-sm text-emerald-800">
                        Selected: <strong>{selectedContent.title}</strong>
                      </p>
                      {mediaUrl(selectedContent.preview_url) && (
                        selectedContent.mime_type?.startsWith("video/") ? (
                          <video className="w-full max-h-48 rounded-lg object-cover" src={mediaUrl(selectedContent.preview_url) ?? undefined} controls preload="metadata" />
                        ) : (
                          <img className="w-full max-h-48 rounded-lg object-cover" src={mediaUrl(selectedContent.preview_url) ?? undefined} alt={selectedContent.title} />
                        )
                      )}
                      <div className="flex gap-3">
                        <button
                          type="button"
                          className="text-xs underline text-stone-500 hover:text-stone-700"
                          onClick={() => setSelectedContentId("")}
                        >
                          Remove
                        </button>
                        <button
                          type="button"
                          className="text-xs underline text-[#0f6e68] hover:text-stone-700"
                          onClick={() => setSelectedContentId("")}
                        >
                          Change
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* ── Upload new ── */}
              {mediaKind !== "none" && contentMode === "upload" && (
                <div className="rounded-xl border-2 border-dashed border-stone-200 bg-stone-50 p-5 space-y-4">
                  <div className="flex items-center gap-2">
                    <span className="text-xl">📁</span>
                    <h3 className="font-semibold text-sm text-stone-700">
                      Upload {mediaKind === "video" ? "a video" : "an image"}
                    </h3>
                  </div>

                  <label className="block text-sm">
                    <span className="font-medium text-stone-600">Name this media</span>
                    <input
                      className="mt-1"
                      placeholder="e.g. Post-op care flyer"
                      value={uploadTitle}
                      onChange={(e) => setUploadTitle(e.target.value)}
                    />
                  </label>

                  {/* Drop zone */}
                  <div
                    className="rounded-xl border-2 border-dashed border-stone-300 bg-white overflow-hidden cursor-pointer hover:border-[#0f6e68]/60 transition-colors"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    {uploadFile ? (
                      <div className="flex flex-col items-center">
                        {uploadFile.type.startsWith("image/") && uploadPreviewUrl ? (
                          <img
                            src={uploadPreviewUrl}
                            alt="Preview"
                            className="w-full h-48 object-cover"
                          />
                        ) : uploadFile.type.startsWith("video/") && uploadPreviewUrl ? (
                          <video src={uploadPreviewUrl} className="w-full h-48 object-cover" controls preload="metadata" />
                        ) : (
                          <div className="h-48 w-full flex flex-col items-center justify-center gap-2 bg-stone-50">
                            <div className="text-4xl">🎬</div>
                            <p className="text-sm font-medium text-stone-700">{uploadFile.name}</p>
                          </div>
                        )}
                        <div className="w-full px-4 py-2 bg-stone-50 border-t border-stone-100 flex items-center justify-between">
                          <p className="text-xs text-stone-500 truncate">{uploadFile.name}</p>
                          <p className="text-xs text-stone-400 flex-shrink-0 ml-2">
                            {(uploadFile.size / 1024).toFixed(0)} KB
                          </p>
                        </div>
                      </div>
                    ) : (
                      <div className="h-36 flex flex-col items-center justify-center gap-2">
                        <div className="text-4xl">⬆️</div>
                        <p className="text-sm font-medium text-stone-600">Click to choose a file</p>
                        <p className="text-xs text-stone-400">
                          {mediaKind === "video" ? "MP4 up to 16 MB" : "JPG or PNG up to 5 MB"}
                        </p>
                      </div>
                    )}
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept={mediaKind === "video" ? "video/mp4" : "image/jpeg,image/png"}
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0] ?? null;
                        setUploadFile(file);
                        if (file) {
                          const kindMismatch =
                            (mediaKind === "image" && !file.type.startsWith("image/")) ||
                            (mediaKind === "video" && !file.type.startsWith("video/"));
                          setUploadError(kindMismatch ? `Please choose a ${mediaKind} file.` : (validateFile(file) ?? ""));
                        }
                      }}
                    />
                  </div>

                  {uploadError && <p className="text-sm text-red-600">{uploadError}</p>}
                  <button
                    className="primary"
                    type="button"
                    disabled={uploading || !uploadFile || !uploadTitle.trim()}
                    aria-busy={uploading}
                    onClick={handleUpload}
                  >
                    {uploading ? "Uploading…" : "Upload & use this media"}
                  </button>
                  <p className="text-xs text-stone-400">
                    {uploading
                      ? "Saving this to the media library…"
                      : !uploadFile
                        ? "Choose a file, then add a name."
                        : !uploadTitle.trim()
                          ? "Add a name so you can find this later."
                          : "This will be saved to your media library automatically."}
                  </p>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ── STEP 3: WhatsApp Message ── */}
        {step === 2 && (
          <div className="space-y-6">
            <div>
              <h2 className="font-display text-2xl text-stone-800 mb-1">Choose a WhatsApp template</h2>
              <p className="text-sm text-stone-500">
                Only approved marketing templates that this campaign can fill are listed. Formats that do not match your
                media stay visible but cannot be selected.
              </p>
            </div>

            {!templatesReady ? (
              <div className="space-y-2" role="status">
                <p className="text-sm text-stone-500">Loading message formats…</p>
                <div className="h-16 animate-pulse rounded-xl bg-stone-100" />
                <div className="h-16 animate-pulse rounded-xl bg-stone-100" />
              </div>
            ) : campaignTemplates.length === 0 && (
              <div className="rounded-xl border-2 border-amber-200 bg-amber-50 p-5">
                <div className="flex items-start gap-3">
                  <span className="text-2xl leading-none">⚠️</span>
                  <div>
                    <p className="font-semibold text-amber-800 text-sm">No compatible message format available</p>
                    <p className="mt-1 text-sm text-amber-700 leading-relaxed">
                      No approved marketing WhatsApp templates were found. Sync templates from Meta, then return here.
                    </p>
                  </div>
                </div>
              </div>
            )}

            <div className="space-y-2.5">
              {campaignTemplates.map((t) => {
                const fit = templateCompatibility(t, attachedMediaType);
                const isSelected = selectedTemplateId === t.id;
                return (
                  <label
                    key={t.id}
                    className={`relative flex rounded-xl border-2 p-4 transition-all duration-150 overflow-hidden ${
                      !fit.compatible
                        ? "cursor-not-allowed border-stone-200 bg-stone-50 opacity-70"
                        : isSelected
                        ? "cursor-pointer border-[#0f6e68] bg-[#0f6e68]/5 shadow-sm"
                        : "cursor-pointer border-stone-200 bg-white hover:border-[#0f6e68]/50 hover:bg-stone-50"
                    }`}
                  >
                    <input
                      type="radio"
                      className="sr-only"
                      checked={isSelected}
                      disabled={!fit.compatible}
                      onChange={() => {
                        if (fit.compatible) setSelectedTemplateId(t.id);
                      }}
                    />
                    {isSelected && fit.compatible && (
                      <div className="absolute left-0 top-0 bottom-0 w-1 rounded-l-xl bg-[#0f6e68]" />
                    )}
                    <div className="flex-1 min-w-0 pl-1">
                      <div className="flex items-start gap-2 flex-wrap">
                        <span className="font-semibold text-sm text-stone-800 break-words">
                          {friendlyTemplateName(t.name)}
                        </span>
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="inline-flex items-center rounded-full bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-600 whitespace-nowrap">
                            {t.category || "Uncategorised"}
                          </span>
                          <span className="inline-flex items-center rounded-full bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-600 whitespace-nowrap uppercase">
                            {t.language}
                          </span>
                          <span className="inline-flex items-center rounded-full bg-blue-50 border border-blue-100 px-2 py-0.5 text-xs font-medium text-blue-600 whitespace-nowrap">
                            {friendlyHeaderLabel(t.header_type)}
                          </span>
                          {templateVariableCount(t.body_preview) >= 2 ? (
                            <span className="inline-flex items-center rounded-full bg-emerald-50 border border-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-700 whitespace-nowrap">
                              Includes your message
                            </span>
                          ) : (
                            <span className="inline-flex items-center rounded-full bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-500 whitespace-nowrap">
                              Fixed wording
                            </span>
                          )}
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${
                              fit.compatible
                                ? "bg-emerald-50 border border-emerald-100 text-emerald-700"
                                : "bg-amber-50 border border-amber-100 text-amber-800"
                            }`}
                          >
                            {fit.compatible ? "Matches this campaign" : "Does not match media"}
                          </span>
                        </div>
                      </div>
                      {t.body_preview && (
                        <p className="mt-2 text-xs text-stone-500 leading-relaxed whitespace-pre-line line-clamp-6 break-words">
                          {renderTemplate(t.body_preview, "[First name]", messageText || "[Your message]")}
                        </p>
                      )}
                      <p className="mt-2 text-xs text-stone-500">{fit.reason}</p>
                    </div>
                    <div className="flex-shrink-0 ml-3 self-start">
                      {isSelected && fit.compatible ? (
                        <span className="w-5 h-5 rounded-full bg-[#0f6e68] flex items-center justify-center text-white text-xs font-bold">
                          ✓
                        </span>
                      ) : (
                        <span className={`w-5 h-5 rounded-full border-2 ${fit.compatible ? "border-stone-300" : "border-stone-200"}`} />
                      )}
                    </div>
                  </label>
                );
              })}
            </div>

            {messageMissing && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                This format includes your message, but you haven't written one yet.{" "}
                <button type="button" className="underline" onClick={() => setStep(1)}>
                  ← Go back and write your message
                </button>
              </div>
            )}
            {messageUnused && (
              <div className="rounded-xl border border-stone-200 bg-stone-50 p-4 text-sm text-stone-600">
                This format has fixed wording, so the message you wrote will not be included. Choose a format marked
                “Includes your message” to send it.
              </div>
            )}
          </div>
        )}

        {/* ── STEP 4: Patients ── */}
        {step === 3 && (
          <div className="space-y-5">
            <div>
              <h2 className="font-display text-2xl text-stone-800 mb-1">Choose recipients</h2>
              <p className="text-sm text-stone-500">
                Tick individual patients below, or use select all for everyone who matches these filters — not only this page.
                Opted-out patients are never sent a campaign.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex items-center gap-2 text-sm text-stone-700">
                <input
                  className="w-auto"
                  type="checkbox"
                  checked={filters.optedInOnly}
                  onChange={(event) => updateFilters({ optedInOnly: event.target.checked })}
                />
                Opted-in patients only
              </label>
              <label className="flex items-center gap-2 text-sm text-stone-700">
                <input
                  className="w-auto"
                  type="checkbox"
                  checked={filters.activeOnly}
                  onChange={(event) => updateFilters({ activeOnly: event.target.checked })}
                />
                Active patients only
              </label>
              <label className="text-sm text-stone-700">
                Interest
                <select
                  className="mt-1 w-full"
                  value={filters.segment}
                  onChange={(event) => updateFilters({ segment: event.target.value })}
                >
                  <option value="">Any interest</option>
                  {AUDIENCES.filter(([value]) => value !== "all_opted_in").map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </select>
                <span className="mt-1 block text-xs text-stone-400">Communication interests already on the patient record. Not a diagnosis.</span>
              </label>
              <label className="text-sm text-stone-700">
                Appointments
                <select
                  className="mt-1 w-full"
                  value={filters.appointment}
                  onChange={(event) => updateFilters({ appointment: event.target.value as AudienceFilters["appointment"] })}
                >
                  <option value="">Any</option>
                  <option value="upcoming">Has an upcoming appointment</option>
                  <option value="none">No upcoming appointment</option>
                </select>
              </label>
              <label className="text-sm text-stone-700">
                Registered from
                <input className="mt-1 w-full" type="date" value={filters.registeredFrom} onChange={(event) => updateFilters({ registeredFrom: event.target.value })} />
              </label>
              <label className="text-sm text-stone-700">
                Registered to
                <input className="mt-1 w-full" type="date" value={filters.registeredTo} onChange={(event) => updateFilters({ registeredTo: event.target.value })} />
              </label>
              <label className="text-sm text-stone-700">
                Last visit from
                <input className="mt-1 w-full" type="date" value={filters.lastVisitFrom} onChange={(event) => updateFilters({ lastVisitFrom: event.target.value })} />
              </label>
              <label className="text-sm text-stone-700">
                Last visit to
                <input className="mt-1 w-full" type="date" value={filters.lastVisitTo} onChange={(event) => updateFilters({ lastVisitTo: event.target.value })} />
              </label>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-semibold text-emerald-700">
                {loadingPatients && !preview ? "Counting recipients…" : `${selectedCount} eligible recipient${selectedCount !== 1 ? "s" : ""}`}
                {selection.mode === "matching" ? " · all matching filters" : ""}
              </span>
              <span className="flex gap-3">
                <button type="button" className="text-xs text-[#0f6e68] underline" onClick={() => setSelection(selectAllMatching())}>
                  Select all eligible
                </button>
                <button type="button" className="text-xs text-stone-500 underline" onClick={() => setSelection(deselectAll())}>
                  Deselect all
                </button>
              </span>
            </div>

            <div>
              <p className="mb-2 text-sm font-medium text-stone-700">Select individual patients</p>
              <input
                placeholder="Search by name or phone…"
                aria-label="Search patients by name or phone"
                value={filters.search}
                onChange={(event) => updateFilters({ search: event.target.value })}
                className={filters.search ? "is-set" : ""}
              />
            </div>

            {previewError && (
              <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{previewError}</p>
            )}

            {loadingPatients && patients.length === 0 ? (
              <div className="space-y-2 py-2" role="status">
                <p className="text-sm text-stone-500">Loading patients…</p>
                <div className="h-14 animate-pulse rounded-xl bg-stone-100" />
                <div className="h-14 animate-pulse rounded-xl bg-stone-100" />
                <div className="h-14 animate-pulse rounded-xl bg-stone-100" />
              </div>
            ) : patients.length === 0 && !loadingPatients ? (
              <div className="rounded-xl border border-dashed border-stone-300 p-6 text-center text-sm text-stone-400">
                {filters.search ? "No patients match your search." : "No patients match these filters."}
              </div>
            ) : (
              <div>
                {loadingPatients && (
                  <p className="mb-2 text-sm text-stone-500" role="status">Updating the list…</p>
                )}
                <div className={`max-h-80 overflow-y-auto space-y-2 pr-1 ${loadingPatients ? "opacity-60" : ""}`}>
                {patients.map((patient) => {
                  const checked = patient.eligible && isSelected(selection, patient.id);
                  return (
                    <label
                      key={patient.id}
                      className={`flex items-center gap-3 rounded-xl border-2 p-3 transition-all ${
                        patient.eligible ? "cursor-pointer" : "cursor-not-allowed opacity-70"
                      } ${
                        checked
                          ? "border-[#0f6e68] bg-[#0f6e68]/5"
                          : "border-stone-200 hover:border-[#0f6e68]/40"
                      }`}
                    >
                      <input
                        className="h-5 w-5 flex-shrink-0 accent-[#0f6e68]"
                        type="checkbox"
                        checked={checked}
                        disabled={!patient.eligible}
                        aria-label={`Select ${patient.name}`}
                        onChange={() => setSelection((current) => togglePatient(current, patient.id))}
                      />
                      <div className="w-9 h-9 rounded-full bg-[#0f6e68]/10 flex items-center justify-center text-[#0f6e68] font-bold text-sm flex-shrink-0">
                        {patient.name.charAt(0).toUpperCase()}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-sm text-stone-800">{patient.name}</p>
                        <p className="text-xs text-stone-400">{patient.phone_number}</p>
                      </div>
                      {patient.exclusion ? (
                        <span className="text-xs text-stone-500 flex-shrink-0">{patient.exclusion}</span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-xs font-medium text-emerald-600 flex-shrink-0">
                          Eligible
                        </span>
                      )}
                    </label>
                  );
                })}
                </div>
              </div>
            )}

            {preview && preview.total > AUDIENCE_PAGE_SIZE && (
              <div className="flex items-center justify-between text-sm text-stone-600">
                <button type="button" className="secondary" disabled={patientPage === 0} onClick={() => setPatientPage((page) => Math.max(0, page - 1))}>
                  Previous
                </button>
                <span>Page {patientPage + 1} of {patientPages}</span>
                <button type="button" className="secondary" disabled={patientPage + 1 >= patientPages} onClick={() => setPatientPage((page) => page + 1)}>
                  Next
                </button>
              </div>
            )}

            <p className="text-xs text-stone-400">
              {preview ? `${preview.total} patient${preview.total !== 1 ? "s" : ""} match these filters.` : "Patients who have opted out are never included."} Choices on other pages stay selected.
            </p>
          </div>
        )}

        {/* ── STEP 5: Preview ── */}
        {step === 4 && (
          <div className="space-y-6">
            <div>
              <h2 className="font-display text-2xl text-stone-800 mb-1">Preview your campaign</h2>
              <p className="text-sm text-stone-500">
                Check how your message will look to recipients before sending.
              </p>
            </div>

            <div className="flex flex-col md:flex-row gap-8 items-start">
              {/* WhatsApp mock */}
              <div>
                <WhatsAppPreview
                  campaignName={campaignName}
                  bodyText={previewBody}
                  selectedContent={selectedContent}
                  recipientCount={selectedCount}
                />
                {previewPatient && (
                  <p className="mt-2 text-center text-xs text-stone-400">
                    Shown as {previewPatient.name} will see it. Each patient sees their own first name.
                  </p>
                )}
              </div>

              {/* Summary */}
              <div className="flex-1 space-y-4">
                <div className="rounded-xl border border-stone-200 overflow-hidden">
                  {[
                    {
                      icon: "📋",
                      label: "Campaign",
                      value: campaignName,
                    },
                    {
                      icon: "📣",
                      label: "Type",
                      value: selectedType?.label ?? "—",
                    },
                    {
                      icon: selectedContent?.mime_type?.startsWith("video/") ? "🎬" : "🖼️",
                      label: "Media",
                      value: selectedContent
                        ? selectedContent.title
                        : contentMode === "none"
                        ? "No media attached"
                        : "—",
                    },
                    {
                      icon: "💬",
                      label: "Message format",
                      value: selectedTemplate ? friendlyTemplateName(selectedTemplate.name) : "None selected",
                    },
                    {
                      icon: "👥",
                      label: "Recipients",
                      value: `${selectedCount} patient${selectedCount !== 1 ? "s" : ""}`,
                    },
                  ].map(({ icon, label, value }) => (
                    <div key={label} className="flex items-start gap-3 border-b border-stone-100 last:border-0 px-4 py-3">
                      <span className="text-lg leading-none mt-0.5">{icon}</span>
                      <div>
                        <p className="text-xs text-stone-400 font-medium uppercase tracking-wide">{label}</p>
                        <p className="text-sm text-stone-800 font-medium mt-0.5">{value}</p>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Warnings */}
                <AudienceBreakdown preview={preview} />
                {previewError && <p className="text-sm text-red-700">{previewError}</p>}

                {!selectedContent && selectedTemplate && selectedTemplate.header_type !== "none" && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-700">
                    ⚠️ This message format expects a {selectedTemplate.header_type}, but no media was attached. The send may fail.
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ── STEP 6: Send ── */}
        {step === 5 && (
          <div className="space-y-6">
            <div>
              <h2 className="font-display text-2xl text-stone-800 mb-1">Send your campaign</h2>
              <p className="text-sm text-stone-500">
                Review and choose when to send this message to {selectedCount} recipient{selectedCount !== 1 ? "s" : ""}.
              </p>
            </div>

            {/* Final summary card */}
            <div className="rounded-xl border border-stone-200 bg-stone-50 p-5 space-y-3">
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div>
                  <p className="text-xs text-stone-400 font-medium uppercase tracking-wide">Campaign</p>
                  <p className="font-semibold text-stone-800 mt-0.5">{campaignName}</p>
                </div>
                <div>
                  <p className="text-xs text-stone-400 font-medium uppercase tracking-wide">Recipients</p>
                  <p className="font-semibold text-stone-800 mt-0.5">{selectedCount} patients</p>
                </div>
                <div>
                  <p className="text-xs text-stone-400 font-medium uppercase tracking-wide">Media</p>
                  <p className="font-semibold text-stone-800 mt-0.5">
                    {selectedContent ? selectedContent.title : "None"}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-stone-400 font-medium uppercase tracking-wide">Message type</p>
                  <p className="font-semibold text-stone-800 mt-0.5 capitalize">
                    {selectedTemplate ? friendlyTemplateName(selectedTemplate.name) : "—"}
                  </p>
                </div>
              </div>
            </div>

            {canSend ? (
            <div className="space-y-3">
              <button
                className="primary w-full py-3 text-base"
                type="button"
                disabled={busy}
                aria-busy={busyMode === "now"}
                onClick={() => submit("now")}
              >
                {busyMode === "now" ? "Sending…" : "🚀 Send now"}
              </button>

              <div className="relative flex items-center gap-3">
                <div className="flex-1 border-t border-stone-200" />
                <span className="text-xs text-stone-400 font-medium">or schedule for later</span>
                <div className="flex-1 border-t border-stone-200" />
              </div>

              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  className="flex-1"
                  type="datetime-local"
                  value={whenAt}
                  disabled={busy}
                  onChange={(e) => setWhenAt(e.target.value)}
                />
                <button
                  className="secondary"
                  type="button"
                  disabled={busy || !whenAt}
                  aria-busy={busyMode === "schedule"}
                  onClick={() => submit("schedule")}
                >
                  {busyMode === "schedule" ? "Saving…" : "Schedule"}
                </button>
              </div>

              <AudienceBreakdown preview={preview} />
              <p className="text-xs text-stone-400">
                The recipient list is saved when you send or schedule. Only eligible patients are included, and an opted-out patient is skipped even if they were eligible earlier.
              </p>
            </div>
            ) : (
              <p className="text-sm text-ink/70">You can prepare a campaign, but sending and scheduling have not been turned on for your account.</p>
            )}
          </div>
        )}

        {/* ── Navigation ── */}
        <div className="mt-8 flex items-center justify-between border-t border-stone-100 pt-5">
          <div>
            {step > 0 && (
              <button className="secondary" type="button" disabled={busy} onClick={() => setStep((s) => s - 1)}>
                ← Back
              </button>
            )}
          </div>
          <div className="text-right">
            {step < STEPS.length - 1 && (
              <button
                className="primary"
                type="button"
                disabled={!canContinue() || busy}
                onClick={() => setStep((s) => s + 1)}
              >
                {continueLabel()}
              </button>
            )}
            {step < STEPS.length - 1 && !canContinue() && (
              <p className="mt-2 max-w-xs text-xs text-clay">{continueHint()}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
