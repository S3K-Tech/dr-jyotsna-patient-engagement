import { FormEvent, useEffect, useRef, useState } from "react";
import { LoadingBlock, PageHeader } from "../components/Layout";
import { api, mediaUrl } from "../services/api";
import type { ContentItem } from "../types";

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const MAX_VIDEO_BYTES = 16 * 1024 * 1024;

function validateFile(file: File): string | null {
  const mime = file.type;
  const isImage = mime === "image/jpeg" || mime === "image/png";
  const isVideo = mime === "video/mp4";
  if (!isImage && !isVideo) return "Only JPG, PNG, or MP4 files are supported.";
  if (isImage && file.size > MAX_IMAGE_BYTES) return "Image must be under 5 MB.";
  if (isVideo && file.size > MAX_VIDEO_BYTES) return "Video must be under 16 MB.";
  return null;
}

export function ContentPage() {
  const [items, setItems] = useState<ContentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<ContentItem | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ContentItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  function load() {
    return api<ContentItem[]>("/api/content")
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  const mediaItems = items.filter(
    (item) => item.mime_type?.startsWith("image/") || item.mime_type?.startsWith("video/"),
  );

  async function confirmDelete() {
    if (!pendingDelete || deleting) return;
    setDeleting(true);
    setError("");
    try {
      await api(`/api/content/${pendingDelete.id}`, { method: "DELETE" });
      setPendingDelete(null);
      setPreview((current) => (current?.id === pendingDelete.id ? null : current));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete this media.");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div>
      <PageHeader title="Media library" />
      <p className="mb-4 max-w-3xl text-sm text-ink/70">
        Upload images and videos to reuse in campaigns. Files are stored through the clinic media service, not only for this session.
      </p>
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <UploadForm onSaved={load} />
        <div className="grid gap-4 md:grid-cols-2">
          {loading && items.length === 0 && <LoadingBlock label="Loading media…" />}
          {mediaItems.map((item) => (
            <article key={item.id} className="panel overflow-hidden">
              <div className="h-40 bg-stone-100">
                {item.preview_url && item.mime_type?.startsWith("video/") ? (
                  <video className="h-full w-full object-cover" src={mediaUrl(item.preview_url) ?? undefined} muted preload="metadata" />
                ) : item.preview_url ? (
                  <img className="h-full w-full object-cover" alt={item.title} src={mediaUrl(item.preview_url) ?? undefined} />
                ) : (
                  <div className="grid h-full place-items-center text-3xl">📄</div>
                )}
              </div>
              <div className="p-4">
                <p className="text-xs uppercase tracking-wide text-ink/50">{item.mime_type?.startsWith("video/") ? "Video" : "Image"}</p>
                <h2 className="mt-1 font-display text-2xl">{item.title}</h2>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button className="secondary" type="button" onClick={() => setPreview(item)}>Preview</button>
                  <button className="secondary" type="button" onClick={() => setPendingDelete(item)}>Delete</button>
                </div>
              </div>
            </article>
          ))}
          {!loading && mediaItems.length === 0 && <p className="text-ink/60">No images or videos yet.</p>}
        </div>
      </div>
      {preview && (
        <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4" onClick={() => setPreview(null)}>
          <div className="panel max-h-[90vh] w-full max-w-2xl overflow-auto p-6" onClick={(event) => event.stopPropagation()}>
            <h2 className="font-display text-3xl">{preview.title}</h2>
            {preview.preview_url && preview.mime_type?.startsWith("video/") ? (
              <video className="mt-4 w-full" controls src={mediaUrl(preview.preview_url) ?? undefined} />
            ) : preview.preview_url ? (
              <img className="mt-4 w-full" alt={preview.title} src={mediaUrl(preview.preview_url) ?? undefined} />
            ) : (
              <p className="mt-4 text-sm text-ink/60">No preview file.</p>
            )}
            <button className="secondary mt-4" type="button" onClick={() => setPreview(null)}>Close</button>
          </div>
        </div>
      )}
      {pendingDelete && (
        <div className="fixed inset-0 z-20 grid place-items-center bg-ink/40 p-4" onClick={() => !deleting && setPendingDelete(null)}>
          <div className="panel w-full max-w-md p-6" onClick={(event) => event.stopPropagation()} role="dialog" aria-labelledby="delete-media-title">
            <h2 id="delete-media-title" className="font-display text-2xl">Delete this media?</h2>
            <p className="mt-2 text-sm text-ink/70">
              “{pendingDelete.title}” will be removed from the library. Media that is already attached to a campaign cannot be deleted.
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <button className="secondary" type="button" disabled={deleting} onClick={() => setPendingDelete(null)}>
                Cancel
              </button>
              <button className="primary" type="button" disabled={deleting} aria-busy={deleting} onClick={confirmDelete}>
                {deleting ? "Deleting…" : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function UploadForm({ onSaved }: { onSaved: () => void | Promise<void> }) {
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [titleError, setTitleError] = useState("");
  const [fileError, setFileError] = useState("");
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    const nextTitle = title.trim() ? "" : "Add a name.";
    const nextFile = file ? (validateFile(file) ?? "") : "Choose an image or video.";
    setTitleError(nextTitle);
    setFileError(nextFile);
    if (nextTitle || nextFile) return;
    lock.current = true;
    setSaving(true);
    setError("");
    const body = new FormData();
    body.set("title", title.trim());
    body.set("description", "");
    body.set("language", "en");
    body.set("category", "clinic_updates");
    body.set("media_type", file!.type.startsWith("video/") ? "video" : "image");
    body.set("file", file!);
    try {
      await api("/api/content", { method: "POST", body });
      setTitle("");
      setFile(null);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }

  return (
    <form className="panel space-y-3 p-4" noValidate onSubmit={onSubmit}>
      <h2 className="font-display text-2xl">Upload media</h2>
      <div>
        <input placeholder="Name this image or video" value={title} aria-invalid={Boolean(titleError)} onChange={(event) => { setTitle(event.target.value); setTitleError(""); }} />
        {titleError && <p className="mt-1 text-xs text-clay">{titleError}</p>}
      </div>
      <div>
        <input
          type="file"
          accept="image/jpeg,image/png,video/mp4"
          onChange={(event) => {
            const next = event.target.files?.[0] ?? null;
            setFile(next);
            setFileError(next ? (validateFile(next) ?? "") : "");
          }}
        />
        {fileError && <p className="mt-1 text-xs text-clay">{fileError}</p>}
        <p className="mt-1 text-xs text-ink/50">JPG or PNG up to 5 MB · MP4 up to 16 MB</p>
      </div>
      {file && previewUrl && (
        file.type.startsWith("video/") ? (
          <video className="w-full rounded-lg" src={previewUrl} controls preload="metadata" />
        ) : (
          <img className="w-full rounded-lg" alt="Upload preview" src={previewUrl} />
        )
      )}
      {error && <p className="text-sm text-clay" role="alert">{error}</p>}
      <button className="primary" type="submit" disabled={saving} aria-busy={saving}>
        {saving ? "Uploading…" : "Save to library"}
      </button>
    </form>
  );
}
