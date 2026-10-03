import { FormEvent, useEffect, useState } from "react";
import { PageHeader } from "../components/Layout";
import { api, mediaUrl } from "../services/api";
import { CATEGORIES, labelFor, type ContentItem } from "../types";

export function ContentPage() {
  const [items, setItems] = useState<ContentItem[]>([]);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<ContentItem | null>(null);

  function load() {
    api<ContentItem[]>("/api/content").then(setItems).catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div>
      <PageHeader title="Content library" />
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <UploadForm onSaved={load} />
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <article key={item.id} className="panel p-4">
              <p className="text-xs uppercase tracking-wide text-ink/50">{labelFor(CATEGORIES, item.category)} · {item.language}</p>
              <h2 className="mt-1 font-display text-2xl">{item.title}</h2>
              <p className="mt-2 text-sm text-ink/75">{item.description}</p>
              <p className="mt-2 text-xs text-ink/50">{item.media_type}</p>
              <button className="secondary mt-3" type="button" onClick={() => setPreview(item)}>Preview</button>
            </article>
          ))}
          {items.length === 0 && <p className="text-ink/60">No content yet.</p>}
        </div>
      </div>
      {preview && (
        <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4" onClick={() => setPreview(null)}>
          <div className="panel max-h-[90vh] w-full max-w-2xl overflow-auto p-6" onClick={(event) => event.stopPropagation()}>
            <h2 className="font-display text-3xl">{preview.title}</h2>
            <p className="mt-2 text-sm">{preview.description}</p>
            {preview.preview_url && preview.mime_type?.startsWith("video/") ? (
              <video className="mt-4 w-full" controls src={mediaUrl(preview.preview_url) ?? undefined} />
            ) : preview.preview_url ? (
              <img className="mt-4 w-full" alt="" src={mediaUrl(preview.preview_url) ?? undefined} />
            ) : (
              <p className="mt-4 text-sm text-ink/60">Text content, no media file.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function UploadForm({ onSaved }: { onSaved: () => void }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("en");
  const [category, setCategory] = useState("clinic_updates");
  const [mediaType, setMediaType] = useState("text");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const body = new FormData();
    body.set("title", title);
    body.set("description", description);
    body.set("language", language);
    body.set("category", category);
    body.set("media_type", mediaType);
    if (file) body.set("file", file);
    try {
      await api("/api/content", { method: "POST", body });
      setTitle("");
      setDescription("");
      setFile(null);
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  return (
    <form className="panel space-y-3 p-4" onSubmit={onSubmit}>
      <h2 className="font-display text-2xl">Add content</h2>
      <input placeholder="Title" value={title} onChange={(event) => setTitle(event.target.value)} required />
      <textarea placeholder="Description" value={description} onChange={(event) => setDescription(event.target.value)} rows={4} />
      <select value={language} onChange={(event) => setLanguage(event.target.value)}>
        <option value="en">English</option>
        <option value="hi">Hindi</option>
        <option value="mr">Marathi</option>
      </select>
      <select value={category} onChange={(event) => setCategory(event.target.value)}>
        {CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
      <select value={mediaType} onChange={(event) => setMediaType(event.target.value)}>
        <option value="text">Educational text</option>
        <option value="image">Image</option>
        <option value="flyer">Flyer</option>
        <option value="video">Video</option>
      </select>
      <input type="file" accept="image/jpeg,image/png,video/mp4" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
      {error && <p className="text-sm text-clay">{error}</p>}
      <button className="primary" type="submit">Save</button>
    </form>
  );
}
