import { FormEvent, useEffect, useState } from "react";
import { PageHeader, StatusBadge } from "../components/Layout";
import { api } from "../services/api";
import type { TemplateItem } from "../types";

export function TemplatesPage() {
  const [items, setItems] = useState<TemplateItem[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({
    name: "",
    language: "en",
    category: "MARKETING",
    status: "approved",
    meta_template_id: "",
    body_preview: "",
  });

  function load() {
    api<TemplateItem[]>("/api/templates").then(setItems).catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, []);

  async function sync() {
    setError("");
    setNotice("");
    try {
      const synced = await api<TemplateItem[]>("/api/templates/sync", { method: "POST" });
      setItems(synced);
      setNotice(`Synced ${synced.length} templates from Meta.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    }
  }

  async function register(event: FormEvent) {
    event.preventDefault();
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
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register template");
    }
  }

  return (
    <div>
      <PageHeader title="Templates" action={<button className="primary" type="button" onClick={sync}>Sync from Meta</button>} />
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
            {items.map((item) => (
              <tr key={item.id} className="border-t border-line">
                <td className="px-4 py-3">{item.name}</td>
                <td>{item.language}</td>
                <td>{item.category || "—"}</td>
                <td><StatusBadge value={item.status} /></td>
                <td>{item.meta_template_id || "—"}</td>
              </tr>
            ))}
            {items.length === 0 && <tr><td className="px-4 py-6 text-ink/60" colSpan={5}>No templates stored.</td></tr>}
          </tbody>
        </table>
      </div>
      <form className="panel mt-6 grid gap-3 p-5 md:grid-cols-2" onSubmit={register}>
        <h2 className="font-display text-2xl md:col-span-2">Register an approved template</h2>
        <input placeholder="Template name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
        <input placeholder="Language code" value={form.language} onChange={(event) => setForm({ ...form, language: event.target.value })} required />
        <input placeholder="Category" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} />
        <input placeholder="Meta template ID" value={form.meta_template_id} onChange={(event) => setForm({ ...form, meta_template_id: event.target.value })} />
        <textarea className="md:col-span-2" placeholder="Body preview" value={form.body_preview} onChange={(event) => setForm({ ...form, body_preview: event.target.value })} rows={3} />
        <button className="primary md:col-span-2" type="submit">Save template record</button>
      </form>
    </div>
  );
}
