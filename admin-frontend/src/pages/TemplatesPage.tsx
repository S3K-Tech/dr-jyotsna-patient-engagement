import { FormEvent, useEffect, useRef, useState } from "react";
import { LoadingRow, PageHeader, StatusBadge } from "../components/Layout";
import { api } from "../services/api";
import type { TemplateItem } from "../types";

export function TemplatesPage() {
  const [items, setItems] = useState<TemplateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [nameError, setNameError] = useState("");
  const [languageError, setLanguageError] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const syncLock = useRef(false);
  const saveLock = useRef(false);
  const [form, setForm] = useState({
    name: "",
    language: "en",
    category: "MARKETING",
    status: "approved",
    meta_template_id: "",
    body_preview: "",
  });

  function load() {
    return api<TemplateItem[]>("/api/templates")
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  async function sync() {
    if (syncLock.current) return;
    syncLock.current = true;
    setSyncing(true);
    setError("");
    setNotice("");
    try {
      const synced = await api<TemplateItem[]>("/api/templates/sync", { method: "POST" });
      setItems(synced);
      setNotice(`Synced ${synced.length} templates from Meta.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    } finally {
      syncLock.current = false;
      setSyncing(false);
    }
  }

  async function register(event: FormEvent) {
    event.preventDefault();
    if (saveLock.current) return;
    const nextName = form.name.trim() ? "" : "Enter the template name.";
    const nextLanguage = form.language.trim() ? "" : "Enter a language code.";
    setNameError(nextName);
    setLanguageError(nextLanguage);
    if (nextName || nextLanguage) return;
    setNameError("");
    setLanguageError("");
    saveLock.current = true;
    setSaving(true);
    setError("");
    try {
      await api("/api/templates", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          meta_template_id: form.meta_template_id || null,
        }),
      });
      setForm({ ...form, name: "", meta_template_id: "", body_preview: "" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register template");
    } finally {
      saveLock.current = false;
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader title="Templates" action={<button className="primary" type="button" onClick={sync} disabled={syncing} aria-busy={syncing}>{syncing ? "Syncing…" : "Sync from Meta"}</button>} />
      <p className="mb-4 max-w-3xl text-sm text-ink/70">
        Campaigns send only templates Meta has approved. Sync pulls them from the WhatsApp Business account. Register is for a template you already created in Business Manager.
      </p>
      {error && <p className="mb-4 text-clay">{error}</p>}
      {notice && <p className="mb-4 text-tide">{notice}</p>}
      <div className="panel overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th>Language</th>
              <th>Category</th>
              <th>Status</th>
              <th>Meta template ID</th>
            </tr>
          </thead>
          <tbody>
            {loading && items.length === 0 && <LoadingRow cols={5} label="Loading templates…" />}
            {items.map((item) => (
              <tr key={item.id} className="border-t border-line">
                <td className="px-4 py-3">{item.name}</td>
                <td>{item.language}</td>
                <td>{item.category || "—"}</td>
                <td><StatusBadge value={item.status} /></td>
                <td>{item.meta_template_id || "—"}</td>
              </tr>
            ))}
            {!loading && items.length === 0 && <tr><td className="px-4 py-6 text-ink/60" colSpan={5}>No templates stored.</td></tr>}
          </tbody>
        </table>
      </div>
      <form className="panel mt-6 grid gap-3 p-5 md:grid-cols-2" noValidate onSubmit={register}>
        <h2 className="font-display text-2xl md:col-span-2">Register an approved template</h2>
        <div>
          <input placeholder="Template name" value={form.name} aria-invalid={Boolean(nameError)} onChange={(event) => { setForm({ ...form, name: event.target.value }); setNameError(""); }} />
          {nameError && <p className="mt-1 text-xs text-clay">{nameError}</p>}
        </div>
        <div>
          <input placeholder="Language code" value={form.language} aria-invalid={Boolean(languageError)} onChange={(event) => { setForm({ ...form, language: event.target.value }); setLanguageError(""); }} />
          {languageError && <p className="mt-1 text-xs text-clay">{languageError}</p>}
        </div>
        <input placeholder="Category" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} />
        <input placeholder="Meta template ID" value={form.meta_template_id} onChange={(event) => setForm({ ...form, meta_template_id: event.target.value })} />
        <textarea className="md:col-span-2" placeholder="Body preview" value={form.body_preview} onChange={(event) => setForm({ ...form, body_preview: event.target.value })} rows={3} />
        <button className="primary md:col-span-2" type="submit" disabled={saving} aria-busy={saving}>{saving ? "Saving…" : "Save template record"}</button>
      </form>
    </div>
  );
}
